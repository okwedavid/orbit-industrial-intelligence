# Attribution & third-party licences

ORBIT's own source is licensed under **Apache License 2.0** (see `LICENSE`). This file records the third-party material the project builds on and the terms that apply.

## Datasets

### MSDD metal-surface defect — `rltjr/metal-surface-defect-v1`

- **Licence:** Creative Commons Attribution 4.0 International (CC BY 4.0)
- **Source:** Hugging Face `rltjr/metal-surface-defect-v1`, a cleaned re-split of MSDD-Prompt-Learning
- **Used for:** training and evaluating `msdd-cls-v1`
- **Terms that matter:** CC BY 4.0 requires attribution, a link to the licence, and an indication of changes. ORBIT re-split at part level and removed empty-label normal images and a Normal polygon class — that is a change, and is stated in the model card.
- **Commercial use:** permitted by CC BY 4.0. **However**, because this is a re-split of an upstream corpus, an organisation that relies commercially on the trained model should verify the upstream dataset's terms independently before doing so. The repository does not grant anything the CDD licence does not.

### NASA C-MAPSS turbofan degradation

- **Source:** NASA Prognostics Center of Excellence (PCoE) dataset repository; a mirrored copy is hosted at HF `ZephyrNTempest/C-MAPSS`
- **Used for:** evaluating `orbit-anomaly-v1` (FD001)
- **Terms:** NASA-published research data. Attribution to NASA PCoE is given here and in the model card. No RUL model is derived or shipped from it — it is used only to evaluate anomaly screening.
- **Commercial use:** evaluate independently; NASA data carries no warranty of fitness.

### AI4I 2020 Predictive Maintenance Dataset

- **Licence:** CC BY 4.0
- **Source:** UCI Machine Learning Repository, dataset id 601
- **Used for:** evaluating `orbit-anomaly-v1`
- **Terms that matter:** attribution required; labels are simulation-derived (stated everywhere the metrics appear).

## Open-source dependencies

All runtime dependencies were checked for licence compatibility with Apache 2.0. Principal ones:

| Component | Licence |
|---|---|
| FastAPI | MIT |
| Uvicorn | BSD-3-Clause |
| SQLAlchemy | MIT |
| Alembic | MIT |
| Pydantic / pydantic-settings | MIT |
| psycopg | LGPL-3.0 (used as a library, unmodified — compatible) |
| argon2-cffi | MIT |
| PyJWT | MIT |
| PostgreSQL | PostgreSQL Licence (permissive) |
| pgvector | PostgreSQL Licence |
| pgvector/pgvector Docker image | PostgreSQL Licence |
| scikit-learn | BSD-3-Clause |
| NumPy | BSD-3-Clause |
| pandas | BSD-3-Clause |
| OpenCV (headless) | Apache 2.0 |
| Pillow | MIT-CMU |
| reportlab | BSD-3-Clause |
| pypdf | BSD-3-Clause |
| structlog | Apache 2.0 / MIT |
| Hugging Face `huggingface_hub` | Apache 2.0 |
| Next.js | MIT |
| React | MIT |
| Three.js | MIT |
| @react-three/fiber / drei | MIT |
| Tailwind CSS | MIT |
| Recharts | MIT |
| lucide-react | ISC |
| Vitest / Testing Library | MIT |

No dependency is GPL/AGPL in a way that would force ORBIT's own source open. psycopg is LGPL-3.0 but is dynamically linked and unmodified, which the licence permits for this use.

## Model weights

- `msdd-cls-v1` is trained in this repository from the CC BY 4.0 dataset above. ORBIT distributes the trained artifact under Apache 2.0 **as a trained model**, while the underlying dataset remains CC BY 4.0. Attribution is carried in the model card and in this file.
- `orbit-anomaly-v1` is code, not a downloaded weight.
- `orbit-idf-hashing-768-v1` uses no third-party weights.

## Fonts and imagery

- The web app uses system fonts — no third-party font files are bundled.
- Icons are from `lucide-react` (ISC).
- No stock photography or third-party illustrations are included. Demonstration images come from the MSDD test split via the seed script and are marked `is_demo`.

## Trademarks

"NASA", "PostgreSQL", "Next.js", "React", "Three.js" and other names are the trademarks of their respective owners. ORBIT claims no affiliation with, or endorsement by, any of them. The Apache 2.0 licence under which ORBIT is released includes a trademark clause that does not grant rights to use contributors' names or marks beyond reasonable and customary attribution.
