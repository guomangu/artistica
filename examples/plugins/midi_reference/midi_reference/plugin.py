"""Strict, bounded Standard MIDI File ↔ event IR reference adapter.

This optional adapter uses only the Python standard library. It preserves the
declared MIDI 1.0 event subset and absolute ticks; it does not play audio,
render sound, or communicate with a MIDI device.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from owow.adapters.base import AdapterHandler, AdapterInput, ExecutionContext


OP_SMF_TO_EVENT_IR = "audio.analyze.smf-to-event-ir"
OP_EVENT_IR_TO_SMF = "audio.synthesize.event-ir-to-smf"

_SCHEMA_VERSION = "1.0.0"
_FORMAT_ID = "owow-smf-events-v1"
_MAX_ARTIFACT_BYTES = 8 * 1024 * 1024
_MAX_TRACKS = 16
_MAX_EVENTS_PER_TRACK = 4096
_MAX_TOTAL_EVENTS = 32768
_MAX_TICK = 0x0FFFFFFF
_MAX_TEXT_META_BYTES = 4096
_READ_CHUNK_BYTES = 64 * 1024
_OUTPUT_CHUNK_BYTES = 64 * 1024

_CHANNEL_EVENT_DATA_LENGTHS = {
    "note_off": 2,
    "note_on": 2,
    "polyphonic_key_pressure": 2,
    "control_change": 2,
    "program_change": 1,
    "channel_pressure": 1,
    "pitch_bend": 2,
}
_STATUS_TO_EVENT = {
    0x8: "note_off",
    0x9: "note_on",
    0xA: "polyphonic_key_pressure",
    0xB: "control_change",
    0xC: "program_change",
    0xD: "channel_pressure",
    0xE: "pitch_bend",
}
_EVENT_TO_STATUS = {name: status for status, name in _STATUS_TO_EVENT.items()}
_JSON_ROOT_KEYS = frozenset({"schema_version", "file_type", "ticks_per_quarter", "tracks"})


class MidiAdapterError(ValueError):
    """The input is outside the declared Standard MIDI File profile."""


class _Cursor:
    """Bounded cursor over one complete SMF or a single MTrk payload."""

    __slots__ = ("data", "offset")

    def __init__(self, data: bytes | memoryview) -> None:
        self.data = memoryview(data)
        self.offset = 0

    @property
    def remaining(self) -> int:
        return len(self.data) - self.offset

    def read_u8(self, label: str) -> int:
        if self.offset >= len(self.data):
            raise MidiAdapterError(f"Le fichier MIDI est tronqué pendant {label}.")
        value = self.data[self.offset]
        self.offset += 1
        return int(value)

    def read(self, length: int, label: str) -> bytes:
        if type(length) is not int or length < 0 or length > self.remaining:
            raise MidiAdapterError(f"La longueur {label} dépasse le bloc MIDI courant.")
        start = self.offset
        self.offset += length
        return bytes(self.data[start : self.offset])

    def read_vlq(self, label: str) -> int:
        """Read one bounded MIDI variable-length quantity.

        Valid one-to-four-byte encodings are accepted even when they use more
        bytes than the minimum representation. The writer emits the shortest
        form. A fifth byte, an unterminated value, or a value above 28 bits is
        rejected.
        """

        value = 0
        for _ in range(4):
            byte = self.read_u8(label)
            value = (value << 7) | (byte & 0x7F)
            if not byte & 0x80:
                if value > _MAX_TICK:
                    raise MidiAdapterError(f"Le VLQ {label} dépasse 268435455.")
                return value
        raise MidiAdapterError(f"Le VLQ {label} occupe plus de quatre octets ou est inachevé.")


def handlers() -> Mapping[str, AdapterHandler]:
    """Return the opt-in handlers without probing or loading any dependency."""

    return {
        OP_SMF_TO_EVENT_IR: _smf_to_ir_handler,
        OP_EVENT_IR_TO_SMF: _ir_to_smf_handler,
    }


def _one_reader(inputs: Mapping[str, Sequence[AdapterInput]], port_id: str) -> AdapterInput:
    if not isinstance(inputs, Mapping) or set(inputs) != {port_id}:
        raise MidiAdapterError("Les ports ne correspondent pas au contrat MIDI.")
    readers = inputs.get(port_id)
    if not isinstance(readers, Sequence) or len(readers) != 1:
        raise MidiAdapterError("Cette opération exige exactement un artefact source.")
    reader = readers[0]
    if not callable(getattr(reader, "read", None)):
        raise MidiAdapterError("Le lecteur d'entrée est invalide.")
    return reader


def _no_parameters(parameters: Mapping[str, Any]) -> None:
    if not isinstance(parameters, Mapping) or parameters:
        raise MidiAdapterError("Ces opérations MIDI n'acceptent aucun paramètre libre.")


def _read_bounded(reader: AdapterInput) -> bytes:
    data = bytearray()
    while True:
        request = min(_READ_CHUNK_BYTES, _MAX_ARTIFACT_BYTES + 1 - len(data))
        if request <= 0:
            raise MidiAdapterError("L'artefact source dépasse la limite de 8 Mio.")
        try:
            chunk = reader.read(request)
        except Exception as exc:
            raise MidiAdapterError("La lecture de l'artefact MIDI a échoué.") from exc
        if not isinstance(chunk, bytes) or len(chunk) > request:
            raise MidiAdapterError("Le lecteur a retourné un bloc MIDI invalide ou trop grand.")
        if not chunk:
            return bytes(data)
        if len(data) + len(chunk) > _MAX_ARTIFACT_BYTES:
            raise MidiAdapterError("L'artefact source dépasse la limite de 8 Mio.")
        data.extend(chunk)


def _reject_json_constant(value: str) -> None:
    raise MidiAdapterError(f"La constante JSON {value} n'est pas finie.")


def _parse_json_integer(token: str) -> int:
    if len(token) > 12:
        raise MidiAdapterError("Un entier JSON dépasse les bornes du profil MIDI.")
    try:
        return int(token)
    except ValueError as exc:
        raise MidiAdapterError("Un entier JSON est invalide.") from exc


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MidiAdapterError("Les clés JSON dupliquées sont refusées.")
        result[key] = value
    return result


def _decode_ir(raw: bytes) -> dict[str, Any]:
    if len(raw) > _MAX_ARTIFACT_BYTES:
        raise MidiAdapterError("L'IR MIDI dépasse la limite de 8 Mio.")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise MidiAdapterError("L'IR MIDI UTF-8 ne peut pas commencer par un BOM.")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
            parse_int=_parse_json_integer,
        )
    except MidiAdapterError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise MidiAdapterError("L'IR doit être un document JSON UTF-8 valide du profil déclaré.") from exc
    if not isinstance(value, dict):
        raise MidiAdapterError("La racine IR doit être un objet JSON.")
    return value


def _strict_object(value: Any, keys: frozenset[str], label: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != keys:
        raise MidiAdapterError(f"{label} doit contenir exactement les champs du profil.")
    return value


def _integer(value: Any, label: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise MidiAdapterError(f"{label} doit être un entier de {minimum} à {maximum}.")
    return value


def _utf8_bytes(value: Any, label: str, maximum: int) -> bytes:
    if not isinstance(value, str):
        raise MidiAdapterError(f"{label} doit être une chaîne UTF-8.")
    try:
        encoded = value.encode("utf-8", errors="strict")
    except UnicodeEncodeError as exc:
        raise MidiAdapterError(f"{label} contient un caractère hors UTF-8.") from exc
    if len(encoded) > maximum:
        raise MidiAdapterError(f"{label} dépasse {maximum} octets UTF-8.")
    return encoded


def _validate_event(event: Any, track_index: int) -> dict[str, Any]:
    if not isinstance(event, dict):
        raise MidiAdapterError("Chaque événement IR doit être un objet JSON.")
    event_type = event.get("type")
    if not isinstance(event_type, str):
        raise MidiAdapterError("Chaque événement IR exige un type reconnu.")
    if event_type in _CHANNEL_EVENT_DATA_LENGTHS:
        value = _strict_object(event, frozenset({"tick", "type", "channel", "data"}), "L'événement Channel Voice")
        tick = _integer(value["tick"], "tick", 0, _MAX_TICK)
        channel = _integer(value["channel"], "channel", 0, 15)
        data = value["data"]
        expected_length = _CHANNEL_EVENT_DATA_LENGTHS[event_type]
        if not isinstance(data, list) or len(data) != expected_length:
            raise MidiAdapterError(f"{event_type} exige exactement {expected_length} octets data.")
        checked_data = [_integer(item, "data byte", 0, 127) for item in data]
        return {"tick": tick, "type": event_type, "channel": channel, "data": checked_data}

    if event_type == "tempo":
        value = _strict_object(event, frozenset({"tick", "type", "microseconds_per_quarter"}), "Le tempo")
        if track_index != 0:
            raise MidiAdapterError("Les événements tempo sont autorisés uniquement dans la piste zéro.")
        return {
            "tick": _integer(value["tick"], "tick", 0, _MAX_TICK),
            "type": "tempo",
            "microseconds_per_quarter": _integer(
                value["microseconds_per_quarter"], "microseconds_per_quarter", 1, 0xFFFFFF
            ),
        }

    if event_type == "time_signature":
        fields = frozenset(
            {
                "tick",
                "type",
                "numerator",
                "denominator_exponent",
                "clocks_per_click",
                "thirty_seconds_per_quarter",
            }
        )
        value = _strict_object(event, fields, "La signature rythmique")
        if track_index != 0:
            raise MidiAdapterError("Les événements de signature rythmique sont autorisés uniquement dans la piste zéro.")
        return {
            "tick": _integer(value["tick"], "tick", 0, _MAX_TICK),
            "type": "time_signature",
            "numerator": _integer(value["numerator"], "numerator", 1, 255),
            "denominator_exponent": _integer(value["denominator_exponent"], "denominator_exponent", 0, 255),
            "clocks_per_click": _integer(value["clocks_per_click"], "clocks_per_click", 0, 255),
            "thirty_seconds_per_quarter": _integer(
                value["thirty_seconds_per_quarter"], "thirty_seconds_per_quarter", 0, 255
            ),
        }

    if event_type == "key_signature":
        value = _strict_object(
            event,
            frozenset({"tick", "type", "sharps_flats", "minor"}),
            "La signature tonale",
        )
        if track_index != 0:
            raise MidiAdapterError("Les signatures tonales sont autorisées uniquement dans la piste zéro.")
        if type(value["minor"]) is not bool:
            raise MidiAdapterError("minor doit être un booléen JSON.")
        return {
            "tick": _integer(value["tick"], "tick", 0, _MAX_TICK),
            "type": "key_signature",
            "sharps_flats": _integer(value["sharps_flats"], "sharps_flats", -7, 7),
            "minor": value["minor"],
        }

    if event_type == "text_meta":
        value = _strict_object(
            event,
            frozenset({"tick", "type", "meta_type", "text"}),
            "Le texte meta",
        )
        text_bytes = _utf8_bytes(value["text"], "text meta", _MAX_TEXT_META_BYTES)
        return {
            "tick": _integer(value["tick"], "tick", 0, _MAX_TICK),
            "type": "text_meta",
            "meta_type": _integer(value["meta_type"], "meta_type", 1, 15),
            "text": text_bytes.decode("utf-8", errors="strict"),
        }

    raise MidiAdapterError("Le type d'événement n'appartient pas au sous-ensemble déclaré.")


def _validate_document(value: Any) -> dict[str, Any]:
    root = _strict_object(value, _JSON_ROOT_KEYS, "La racine IR")
    if root["schema_version"] != _SCHEMA_VERSION:
        raise MidiAdapterError("schema_version doit valoir 1.0.0.")
    file_type = _integer(root["file_type"], "file_type", 0, 1)
    ticks_per_quarter = _integer(root["ticks_per_quarter"], "ticks_per_quarter", 1, 32767)
    tracks = root["tracks"]
    if not isinstance(tracks, list):
        raise MidiAdapterError("tracks doit être un tableau JSON.")
    if file_type == 0 and len(tracks) != 1:
        raise MidiAdapterError("Un fichier Type 0 exige exactement une piste.")
    if file_type == 1 and not 1 <= len(tracks) <= _MAX_TRACKS:
        raise MidiAdapterError("Un fichier Type 1 exige de 1 à 16 pistes.")

    checked_tracks: list[dict[str, Any]] = []
    total_events = 0
    for track_index, track in enumerate(tracks):
        item = _strict_object(track, frozenset({"end_tick", "events"}), "Une piste IR")
        end_tick = _integer(item["end_tick"], "end_tick", 0, _MAX_TICK)
        events = item["events"]
        if not isinstance(events, list) or len(events) > _MAX_EVENTS_PER_TRACK:
            raise MidiAdapterError("Une piste dépasse 4096 événements IR.")
        total_events += len(events)
        if total_events > _MAX_TOTAL_EVENTS:
            raise MidiAdapterError("Le fichier dépasse 32768 événements IR.")

        checked_events: list[dict[str, Any]] = []
        previous_tick = -1
        for event in events:
            checked = _validate_event(event, track_index)
            tick = checked["tick"]
            if tick < previous_tick:
                raise MidiAdapterError("Les événements d'une piste doivent rester en ticks non décroissants.")
            if tick > end_tick:
                raise MidiAdapterError("Un événement dépasse end_tick de sa piste.")
            previous_tick = tick
            checked_events.append(checked)
        checked_tracks.append({"end_tick": end_tick, "events": checked_events})

    return {
        "schema_version": _SCHEMA_VERSION,
        "file_type": file_type,
        "ticks_per_quarter": ticks_per_quarter,
        "tracks": checked_tracks,
    }


def _encode_ir(value: dict[str, Any]) -> bytes:
    checked = _validate_document(value)
    try:
        raw = (
            json.dumps(checked, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))
            + "\n"
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise MidiAdapterError("L'IR MIDI ne peut pas être encodé en JSON UTF-8.") from exc
    if len(raw) > _MAX_ARTIFACT_BYTES:
        raise MidiAdapterError("L'IR MIDI canonique dépasse la limite de 8 Mio.")
    return raw


def _decode_track(track_bytes: memoryview, track_index: int) -> dict[str, Any]:
    cursor = _Cursor(track_bytes)
    absolute_tick = 0
    running_status: int | None = None
    events: list[dict[str, Any]] = []
    total_track_events = 0
    end_tick: int | None = None

    while cursor.remaining:
        delta = cursor.read_vlq("delta time")
        absolute_tick += delta
        if absolute_tick > _MAX_TICK:
            raise MidiAdapterError("Le tick absolu dépasse 268435455.")

        first = cursor.read_u8("event status")
        if first & 0x80:
            status = first
            if 0x80 <= status <= 0xEF:
                running_status = status
            elif status == 0xFF:
                running_status = None
                meta_type = cursor.read_u8("meta type")
                meta_length = cursor.read_vlq("meta length")
                if meta_type == 0x2F:
                    if meta_length != 0:
                        raise MidiAdapterError("End-of-Track doit avoir une longueur nulle.")
                    if cursor.remaining != 0:
                        raise MidiAdapterError("Aucun événement ni octet n'est admis après End-of-Track.")
                    end_tick = absolute_tick
                    break
                event = _decode_meta(cursor, meta_type, meta_length, absolute_tick, track_index)
                events.append(event)
                total_track_events += 1
                if total_track_events > _MAX_EVENTS_PER_TRACK:
                    raise MidiAdapterError("Une piste dépasse 4096 événements IR.")
                continue
            else:
                raise MidiAdapterError("SysEx et statuts système sont hors du profil MIDI.")
            first_data: int | None = None
        else:
            if running_status is None:
                raise MidiAdapterError("Un octet data sans running-status valide est refusé.")
            status = running_status
            first_data = first

        status_kind = status >> 4
        event_type = _STATUS_TO_EVENT.get(status_kind)
        if event_type is None:
            raise MidiAdapterError("Un statut Channel Voice inconnu est refusé.")
        needed = _CHANNEL_EVENT_DATA_LENGTHS[event_type]
        channel_data: list[int] = []
        if first_data is not None:
            if first_data >= 0x80:
                raise MidiAdapterError("Un octet data MIDI doit être inférieur à 128.")
            channel_data.append(first_data)
        while len(channel_data) < needed:
            data_byte = cursor.read_u8("Channel Voice data")
            if data_byte >= 0x80:
                raise MidiAdapterError("Un octet data MIDI doit être inférieur à 128.")
            channel_data.append(data_byte)
        events.append(
            {
                "tick": absolute_tick,
                "type": event_type,
                "channel": status & 0x0F,
                "data": channel_data,
            }
        )
        total_track_events += 1
        if total_track_events > _MAX_EVENTS_PER_TRACK:
            raise MidiAdapterError("Une piste dépasse 4096 événements IR.")

    if end_tick is None:
        raise MidiAdapterError("Chaque piste MIDI doit se terminer par un End-of-Track terminal.")
    if len(events) > _MAX_EVENTS_PER_TRACK:
        raise MidiAdapterError("Une piste dépasse 4096 événements IR.")
    return {"end_tick": end_tick, "events": events}


def _decode_meta(
    cursor: _Cursor,
    meta_type: int,
    meta_length: int,
    absolute_tick: int,
    track_index: int,
) -> dict[str, Any]:
    if 1 <= meta_type <= 15:
        if meta_length > _MAX_TEXT_META_BYTES:
            raise MidiAdapterError("Un texte meta dépasse 4096 octets UTF-8.")
        payload = cursor.read(meta_length, "text meta")
        try:
            text = payload.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise MidiAdapterError("Un texte meta doit être un payload UTF-8 valide.") from exc
        return {"tick": absolute_tick, "type": "text_meta", "meta_type": meta_type, "text": text}

    if meta_type == 0x51:
        if track_index != 0:
            raise MidiAdapterError("Le tempo meta est autorisé uniquement dans la piste zéro.")
        if meta_length != 3:
            raise MidiAdapterError("Le tempo meta doit contenir exactement trois octets.")
        payload = cursor.read(3, "tempo meta")
        tempo = int.from_bytes(payload, "big")
        if tempo == 0:
            raise MidiAdapterError("La valeur tempo zéro est refusée.")
        return {"tick": absolute_tick, "type": "tempo", "microseconds_per_quarter": tempo}

    if meta_type == 0x58:
        if track_index != 0:
            raise MidiAdapterError("La signature rythmique meta est autorisée uniquement dans la piste zéro.")
        if meta_length != 4:
            raise MidiAdapterError("La signature rythmique meta doit contenir exactement quatre octets.")
        numerator, denominator_exponent, clocks_per_click, thirty_seconds_per_quarter = (
            cursor.read(4, "time signature meta")
        )
        if numerator == 0:
            raise MidiAdapterError("Le numérateur de signature rythmique doit être positif.")
        return {
            "tick": absolute_tick,
            "type": "time_signature",
            "numerator": numerator,
            "denominator_exponent": denominator_exponent,
            "clocks_per_click": clocks_per_click,
            "thirty_seconds_per_quarter": thirty_seconds_per_quarter,
        }

    if meta_type == 0x59:
        if track_index != 0:
            raise MidiAdapterError("La signature tonale meta est autorisée uniquement dans la piste zéro.")
        if meta_length != 2:
            raise MidiAdapterError("La signature tonale meta doit contenir exactement deux octets.")
        signed_sf, minor = cursor.read(2, "key signature meta")
        sharps_flats = signed_sf if signed_sf < 0x80 else signed_sf - 0x100
        if not -7 <= sharps_flats <= 7 or minor not in (0, 1):
            raise MidiAdapterError("Les valeurs de signature tonale sortent du profil MIDI déclaré.")
        return {
            "tick": absolute_tick,
            "type": "key_signature",
            "sharps_flats": sharps_flats,
            "minor": bool(minor),
        }

    raise MidiAdapterError("Le type meta MIDI n'est pas déclaré dans le sous-ensemble.")


def _parse_smf(raw: bytes) -> dict[str, Any]:
    if len(raw) > _MAX_ARTIFACT_BYTES:
        raise MidiAdapterError("Le fichier SMF dépasse 8 Mio.")
    cursor = _Cursor(raw)
    if cursor.read(4, "identifiant MThd") != b"MThd":
        raise MidiAdapterError("Le fichier doit commencer par un chunk MThd.")
    header_length = int.from_bytes(cursor.read(4, "longueur MThd"), "big")
    if header_length != 6:
        raise MidiAdapterError("Le chunk MThd doit avoir exactement six octets.")
    file_type = int.from_bytes(cursor.read(2, "format SMF"), "big")
    track_count = int.from_bytes(cursor.read(2, "nombre de pistes"), "big")
    division = int.from_bytes(cursor.read(2, "division SMF"), "big")
    if file_type not in (0, 1):
        raise MidiAdapterError("Seuls les fichiers Standard MIDI de type 0 ou 1 sont pris en charge.")
    if file_type == 0 and track_count != 1:
        raise MidiAdapterError("Un fichier type 0 exige exactement une piste.")
    if file_type == 1 and not 1 <= track_count <= _MAX_TRACKS:
        raise MidiAdapterError("Un fichier type 1 exige de 1 à 16 pistes.")
    if division & 0x8000 or not 1 <= division <= 0x7FFF:
        raise MidiAdapterError("Seule une division PPQ de 1 à 32767 est prise en charge; SMPTE est refusé.")

    tracks: list[dict[str, Any]] = []
    total_events = 0
    for track_index in range(track_count):
        if cursor.read(4, "identifiant MTrk") != b"MTrk":
            raise MidiAdapterError("Les chunks attendus après MThd doivent être MTrk dans l'ordre.")
        track_length = int.from_bytes(cursor.read(4, "longueur MTrk"), "big")
        track_bytes = cursor.read(track_length, "payload MTrk")
        track = _decode_track(memoryview(track_bytes), track_index)
        total_events += len(track["events"])
        if total_events > _MAX_TOTAL_EVENTS:
            raise MidiAdapterError("Le fichier dépasse 32768 événements IR.")
        tracks.append(track)

    if cursor.remaining != 0:
        raise MidiAdapterError("Les chunks inconnus et octets après les pistes déclarées sont refusés.")
    return _validate_document(
        {
            "schema_version": _SCHEMA_VERSION,
            "file_type": file_type,
            "ticks_per_quarter": division,
            "tracks": tracks,
        }
    )


def _encode_vlq(value: int) -> bytes:
    _integer(value, "VLQ", 0, _MAX_TICK)
    bytes_reversed = [value & 0x7F]
    value >>= 7
    while value:
        bytes_reversed.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(bytes_reversed))


def _encode_event(event: dict[str, Any], delta: int) -> bytes:
    encoded = bytearray(_encode_vlq(delta))
    event_type = event["type"]
    if event_type in _CHANNEL_EVENT_DATA_LENGTHS:
        status = (_EVENT_TO_STATUS[event_type] << 4) | event["channel"]
        encoded.append(status)
        encoded.extend(event["data"])
    elif event_type == "tempo":
        encoded.extend(b"\xff\x51\x03")
        encoded.extend(event["microseconds_per_quarter"].to_bytes(3, "big"))
    elif event_type == "time_signature":
        encoded.extend(b"\xff\x58\x04")
        encoded.extend(
            bytes(
                (
                    event["numerator"],
                    event["denominator_exponent"],
                    event["clocks_per_click"],
                    event["thirty_seconds_per_quarter"],
                )
            )
        )
    elif event_type == "key_signature":
        encoded.extend(b"\xff\x59\x02")
        encoded.append(event["sharps_flats"] & 0xFF)
        encoded.append(1 if event["minor"] else 0)
    elif event_type == "text_meta":
        payload = _utf8_bytes(event["text"], "text meta", _MAX_TEXT_META_BYTES)
        encoded.append(0xFF)
        encoded.append(event["meta_type"])
        encoded.extend(_encode_vlq(len(payload)))
        encoded.extend(payload)
    else:
        raise MidiAdapterError("Le type d'événement n'appartient pas au sous-ensemble déclaré.")
    return bytes(encoded)


def _encode_track(track: dict[str, Any]) -> bytes:
    payload = bytearray()
    previous_tick = 0
    for event in track["events"]:
        tick = event["tick"]
        delta = tick - previous_tick
        if delta < 0:
            raise MidiAdapterError("Les événements doivent être ordonnés avant l'encodage MIDI.")
        payload.extend(_encode_event(event, delta))
        previous_tick = tick
    end_delta = track["end_tick"] - previous_tick
    if end_delta < 0:
        raise MidiAdapterError("end_tick ne peut pas précéder le dernier événement.")
    payload.extend(_encode_vlq(end_delta))
    payload.extend(b"\xff\x2f\x00")
    return bytes(payload)


def _encode_smf(value: dict[str, Any]) -> bytes:
    checked = _validate_document(value)
    file_type = checked["file_type"]
    tracks = checked["tracks"]
    output = bytearray(b"MThd\x00\x00\x00\x06")
    output.extend(file_type.to_bytes(2, "big"))
    output.extend(len(tracks).to_bytes(2, "big"))
    output.extend(checked["ticks_per_quarter"].to_bytes(2, "big"))
    for track in tracks:
        payload = _encode_track(track)
        output.extend(b"MTrk")
        output.extend(len(payload).to_bytes(4, "big"))
        output.extend(payload)
        if len(output) > _MAX_ARTIFACT_BYTES:
            raise MidiAdapterError("Le SMF canonique dépasse 8 Mio.")
    if len(output) > _MAX_ARTIFACT_BYTES:
        raise MidiAdapterError("Le SMF canonique dépasse 8 Mio.")
    return bytes(output)


def _chunks(data: bytes) -> Iterable[bytes]:
    for offset in range(0, len(data), _OUTPUT_CHUNK_BYTES):
        yield data[offset : offset + _OUTPUT_CHUNK_BYTES]


def _smf_to_ir_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    result = _parse_smf(_read_bounded(_one_reader(inputs, "smf")))
    return {"events": _chunks(_encode_ir(result))}


def _ir_to_smf_handler(
    inputs: Mapping[str, Sequence[AdapterInput]],
    parameters: Mapping[str, Any],
    context: ExecutionContext,
) -> Mapping[str, Iterable[bytes]]:
    del context
    _no_parameters(parameters)
    result = _validate_document(_decode_ir(_read_bounded(_one_reader(inputs, "events"))))
    return {"smf": _chunks(_encode_smf(result))}
