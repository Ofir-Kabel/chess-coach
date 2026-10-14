# מתודולוגיית פרויקטים

המסמך מגדיר איך כל פרויקט בנוי, איך עובדים עליו, ואיך הוא מתממשק עם Git ו-GitHub.
המטרה: כל פרויקט נראה אותו דבר, עולה באותן פקודות, ומוכן לשיתוף מהיום הראשון.

## 1. עקרונות

1. **מבנה אחיד.** כל פרויקט נוצר מאותה תבנית (`/new-project`). לא ממציאים מבנה חדש.
2. **הסביבה משוחזרת מקוד.** כל מה שצריך כדי להריץ את הפרויקט כתוב בקבצים: `requirements*.txt`, `.env.example`, `README.md`.
3. **סודות לא נכנסים ל-Git.** ערכים אמיתיים רק ב-`.env`. ב-Git יש רק `.env.example` עם ערכים לדוגמה.
4. **`main` תמיד ירוק.** הקוד ב-`main` מפורמט, עובר lint ועובר טסטים.
5. **שינוי אחד, ענף אחד, commit ברור.**

## 2. מבנה הפרויקט

```
my-project/
├── .github/
│   ├── workflows/ci.yml          בדיקות אוטומטיות ב-GitHub בכל push ו-PR
│   └── pull_request_template.md  צ'קליסט לכל Pull Request
├── .vscode/                      הגדרות עורך משותפות
├── docs/METHODOLOGY.md           המסמך הזה
├── src/my_project/               כל הקוד
│   ├── __init__.py               גרסה (__version__)
│   ├── __main__.py               הרצה עם python -m my_project
│   ├── config.py                 המקום היחיד שקורא משתני סביבה
│   └── main.py
├── tests/                        טסטים (pytest)
├── .env                          ערכים אמיתיים, מקומי בלבד (ב-.gitignore)
├── .env.example                  תבנית למשתני הסביבה, נכנס ל-Git
├── .venv/                        הסביבה הווירטואלית, מקומי בלבד (ב-.gitignore)
├── .editorconfig / .gitattributes / .gitignore
├── CHANGELOG.md                  יומן שינויים לפי גרסאות
├── CLAUDE.md                     הוראות ל-Claude Code בפרויקט
├── CONTRIBUTING.md               תהליך העבודה עם Git
├── README.md                     מה זה, איך מתקינים, איך מריצים
├── pyproject.toml                הגדרות החבילה, ruff ו-pytest
├── requirements.txt              תלויות ריצה
└── requirements-dev.txt          תלויות פיתוח (כולל requirements.txt)
```

### פרופילים

אפשר לשלב כמה פרופילים בפרויקט אחד:

| פרופיל | מה נוסף | תלויות |
|--------|---------|--------|
| `cli` | `src/<pkg>/cli.py` עם argparse ופקודת מסוף בשם הפרויקט | אין |
| `api` | `src/<pkg>/api/` עם FastAPI ונקודת `/health` | fastapi, uvicorn |
| `data` | `src/<pkg>/data/`, `data/raw`, `data/processed`, `notebooks/` | pandas, matplotlib, ipykernel |
| `bot` | `src/<pkg>/bot/client.py`, לקוח HTTP עם timeout ו-retry | httpx, tenacity |

## 3. סביבה (venv)

- כל פרויקט מקבל `.venv` משלו בתיקיית הפרויקט. לא מתקינים חבילות ל-Python הגלובלי.
- הפעלה ב-Windows: `.venv\Scripts\Activate.ps1`. ב-macOS/Linux: `source .venv/bin/activate`.
- התקנה: `python -m pip install -r requirements-dev.txt`. הפקודה מתקינה גם את הפרויקט עצמו במצב editable (`-e .`).
- הסביבה נשברה? מוחקים את `.venv` ובונים מחדש. זה תמיד בטוח.

## 4. תלויות

- **תלות שהקוד צריך בזמן ריצה:** מוסיפים שורה ל-`requirements.txt`, למשל `requests>=2.32`.
- **כלי פיתוח בלבד** (טסטים, lint, notebooks): מוסיפים ל-`requirements-dev.txt`.
- אחרי כל שינוי מריצים שוב: `python -m pip install -r requirements-dev.txt`.
- `requirements.txt` הוא המקור היחיד לתלויות. `pyproject.toml` קורא ממנו, ולכן לא כותבים תלויות פעמיים.
- לפני שחרור גרסה אפשר לנעול גרסאות מדויקות: `python -m pip freeze --exclude-editable > requirements.lock.txt`.

## 5. הגדרות וסודות (.env)

1. משתנה חדש נכנס ל-**שלושה** מקומות:
   - `.env`: הערך האמיתי.
   - `.env.example`: שם המשתנה עם ערך לדוגמה או ריק.
   - `config.py`: שדה ב-`Settings`.
2. בקוד משתמשים רק ב-`from my_project.config import settings`. אף קובץ אחר לא קורא ל-`os.getenv`.
3. מפתח API, סיסמה או טוקן לא נכתבים בקוד, ב-commit, ב-issue או בצילום מסך.
4. סוד נכנס בטעות ל-Git? מחליפים אותו מיד אצל הספק. מחיקה מההיסטוריה לא מספיקה.

## 6. איכות קוד

| כלי | פקודה | תפקיד |
|-----|-------|-------|
| ruff | `ruff format .` | פורמט אחיד |
| ruff | `ruff check .` (`--fix` לתיקון אוטומטי) | lint ומיון imports |
| pytest | `pytest` | טסטים |

- לפני כל commit שלוש הפקודות עוברות.
- אותן פקודות רצות ב-GitHub Actions (`ci.yml`) בכל push ל-`main` ובכל Pull Request.
- לכל מודול ב-`src/` יש קובץ טסט מקביל ב-`tests/`.
- ב-VS Code: מתקינים את התוספים המומלצים (חלון ההמלצות קופץ אוטומטית). פורמט ושמירה מתבצעים יחד.

## 7. Git

### התחלה

הסקריפט מריץ `git init` על ענף `main` ויוצר commit ראשון: `chore: initial project scaffold`.

### חיבור ל-GitHub (פעם אחת לכל פרויקט)

1. ב-github.com: **New repository**. אותו שם כמו הפרויקט. **לא** מסמנים README, .gitignore או license, כי הם כבר קיימים.
2. בתיקיית הפרויקט:
   ```bash
   git remote add origin https://github.com/<user>/<project>.git
   git push -u origin main
   ```
3. מומלץ: **Settings > Branches > Add rule** על `main`, עם "Require a pull request" ו-"Require status checks (CI)".

### עבודה יומיומית

```bash
git switch main
git pull
git switch -c feat/short-topic     # ענף לכל שינוי
# עבודה + commits קטנים
git push -u origin feat/short-topic
# Pull Request ב-GitHub, מחכים ל-CI ירוק, Squash and merge
git switch main
git pull
git branch -d feat/short-topic
```

**שמות ענפים:** `feat/`, `fix/`, `docs/`, `refactor/`, `test/`, `chore/` + נושא קצר באנגלית עם מקפים.

### הודעות commit: Conventional Commits

```
<type>(<scope אופציונלי>): <תיאור בציווי, באנגלית, עד 72 תווים>
```

| type | מתי |
|------|-----|
| `feat` | יכולת חדשה |
| `fix` | תיקון באג |
| `docs` | תיעוד בלבד |
| `refactor` | שינוי מבנה בלי שינוי התנהגות |
| `test` | טסטים |
| `chore` | תחזוקה, תלויות, הגדרות |
| `ci` / `build` / `perf` | CI, בנייה, ביצועים |

דוגמאות: `feat(api): add /users endpoint`, `fix: handle empty CSV files`.

## 8. גרסאות ושחרור

- גרסאות לפי [SemVer](https://semver.org/): `MAJOR.MINOR.PATCH`.
  - PATCH: תיקון באג.
  - MINOR: יכולת חדשה שלא שוברת קוד קיים.
  - MAJOR: שינוי שובר.
- הגרסה כתובה במקום אחד: `__version__` ב-`src/<pkg>/__init__.py`.
- כל שינוי שהמשתמש מרגיש נרשם ב-`CHANGELOG.md` תחת `[Unreleased]`.

**שחרור:**
1. מעדכנים `__version__`.
2. ב-`CHANGELOG.md` מעבירים את `[Unreleased]` לכותרת `[X.Y.Z] - YYYY-MM-DD`.
3. `git commit -am "chore: release vX.Y.Z"`
4. `git tag vX.Y.Z` ואז `git push origin main --tags`

## 9. צ'קליסט לפרויקט חדש

- [ ] נוצר עם `/new-project`, עם תיאור בשורה אחת.
- [ ] `pytest` עובר מקומית.
- [ ] `.env` מולא בערכים אמיתיים, ו-`.env.example` מעודכן.
- [ ] README: סעיף Usage מתאר מה הפרויקט עושה בפועל.
- [ ] ריפו ב-GitHub חובר ונדחף, ו-CI ירוק.
- [ ] כלל הגנה על `main` הוגדר ב-GitHub (מומלץ).
