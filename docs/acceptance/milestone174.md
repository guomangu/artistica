# J174 — clarifier la portée financière de `Loading`

## Critères d’acceptation documentaires

- [x] Le runbook distingue le pull d’image Docker géré par le fournisseur
  pendant `Loading` des modèles/outils et composants de job `kind=container`
  téléchargés dans le conteneur après `Running` pendant le rush. Ces derniers
  comptent en ingress selon les octets et tarifs de l’offre, et leur durée est
  déjà comprise dans le compute de l’instance active.
- [x] Les lignes de coûts restent séparées : compute des instances
  actives/connectées au temps; stockage selon allocation et durée, budgété de
  la création jusqu’à confirmation de `Destroy`; ingress/egress selon le
  volume d’octets transférés et les tarifs applicables.
- [x] Les textes officiels ne permettent pas d’attribuer avec certitude le pull
  Docker de `Loading` à un transfert utilisateur, à un payeur ou à une ligne.
  Il n’est donc déclaré ni gratuitement exonéré ni automatiquement imputé à
  l’ingress utilisateur. L’absence de coût attribué pour cette ligne ne rend
  jamais le coût total du job nul.
- [x] Aucune économie supposée de `Loading` ne réduit le prévisionnel, la
  réserve ou le plafond cumulatif de **5,00 USD**. Jusqu’à clarification ou
  quote applicable, l’opérateur bloque le gate ou couvre conservativement
  l’exposition dans les durées, montants ou la réserve. Le prévol hors ligne
  ne prétend pas détecter `Loading` automatiquement.
- [x] Le rush reste continu, sans action Pause/Stop entre les étapes ou pendant
  les téléchargements; la réserve conservatrice demeure disponible jusqu’à la
  fin et à la confirmation de `Destroy`.

## Sources primaires consultées le 2026-12-14

- [Vast.ai Billing](https://github.com/vast-ai/docs/blob/main/guides/reference/billing.mdx) — compute par seconde à l’état actif/connecté, stockage et bandwidth selon leurs lignes applicables.
- [Vast.ai Pricing](https://github.com/vast-ai/docs/blob/main/guides/instances/pricing.mdx) — allocation, taux de stockage et prix variables selon l’offre.
- [Vast.ai Managing Instances](https://github.com/vast-ai/docs/blob/main/guides/instances/manage-instances.mdx) — téléchargement de l’image Docker pendant `Loading` et portée de la FAQ « not charged ».
- [Vast.ai Data Movement](https://github.com/vast-ai/docs/blob/main/guides/instances/storage/data-movement.mdx) — transferts et tarifs des options de déplacement des données.

Cette grille consigne une revue documentaire statique, pas une mesure de
facturation ni un devis valable pour une offre future. Aucun test, build,
import, runtime, accès API/Vast.ai, SSH, réseau, modèle, téléchargement ou GPU
n’est effectué.
