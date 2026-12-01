# Доказ гейта — PayPilot

**Система:** PayPilot · **Дата:** 2026-12-01 · **Мандат:** Ship it · **Авторка:** Leed131

**Репозиторій:** https://github.com/Leed131/paypilot-l12 · **Workflow:** [eval-gate.yml](https://github.com/Leed131/paypilot-l12/blob/8661355efaf1a4992490e4fac01976c3e8505bbc/.github/workflows/eval-gate.yml) · **Профіль:** `clean` · **Локальний суддя L10:** `qwen2.5:7b` через Ollama.

Статус лабораторної: smoke та справжній чистий daily у CI зелені; локальний release виміряно, його докази перевірено окремим CI-запуском із пропущеним deployment. Обов’язковий daily зупинив мердж PR із D19; PR закрито без мерджу, `main` збережено чистим і захищеним. Власне рев'ю політики та декларація для ДЗ залишаються окремим наступним етапом.

## Прогноз перед кроком 1

| Що прогнозуєте | Зараз — відповідь перед першим запуском | Після лабораторної |
| --- | --- | --- |
| Скільки кроків workflow знадобиться до червоного PR на власному кейсі | Близько 5 | У daily описано 13 кроків YAML; evaluator — десятий із них. У GitHub він має номер 11 через автоматичний `Set up job`. Саме цей крок повернув 1 у D19-прогоні. |
| Скільки полів звіту збігається між локальним і CI-прогоном | 5 із 6; `elapsed` має право відрізнятися | 5 із 6: усі п'ять полів умов однакові; `elapsed` — 166,8 с локально та 146,3 с у CI. |

Дослівна відповідь учасниці, збережена до першого workflow:

> 1. Кроки workflow: близько 5. Checkout, встановлення Python і залежностей, запуск стенду, прогін контуру, а на останньому кроці код повернення 1 робить PR червоним.
> 2. Поля звіту: 5 з 6. prompt_version, set_hash, profile, judge_model і rubric_version мають збігтися, бо код, набори й промпт ті самі. elapsed у CI буде інший, бо інша машина.

**На що пішла різниця:** додали окремі checkout залежностей, перевірки перед платним викликом, передавання секрету, збереження свіжого звіту, артефакт і прибирання стенду; прогноз щодо п'яти однакових полів справдився.

## 1. Smoke і daily-шар

| Перевірка | Посилання / доказ | Результат |
| --- | --- | --- |
| Smoke `docker compose run --rm eval --dry-run` на PR зелений | [Перший smoke, run 46583357834](https://github.com/Leed131/paypilot-l12/actions/runs/46583357834), [PR #2](https://github.com/Leed131/paypilot-l12/pull/2). 24 component-тести пройшли; модель не викликалась. | так |
| Що надрукував dry-run | `SET=l03`, `GATE=daily`: 37 кейсів / 37 запланованих викликів агента / 0 судді, `set_hash=bef6e937ed2d`; [повторна перевірка джерел](https://github.com/Leed131/paypilot-l12/actions/runs/46584984989). | — |
| Секрет провайдера додано до GitHub Actions | `OPENROUTER_API_KEY` передано native helper через stdin 2026-12-01 о 14:34:50 UTC. Значення ключа у звітах і Git відсутнє. Успішний live daily підтвердив працездатність налаштування. | так |
| Повний daily `SET=l03 GATE=daily PROFILE=clean` зелений, код 0 | [Run 46671703492, job daily](https://github.com/Leed131/paypilot-l12/actions/runs/46671703492/job/142728389649): 37 passed / 0 failed / 0 skipped, 37 викликів агента, 146,3 с, $0,0155. | так |
| Код повернення контуру не ігнорується | [Крок Run the full daily contour](https://github.com/Leed131/paypilot-l12/blob/8661355efaf1a4992490e4fac01976c3e8505bbc/.github/workflows/eval-gate.yml#L93): немає `continue-on-error` чи `\|\| true`; артефакт і cleanup мають окремий `if: always()`. | так |
| У daily немає кейсів `runs: 5` і `assertion: judge` | 37/37/0 у dry-run; контракт [test_ci_dataset_contracts.py](https://github.com/Leed131/paypilot-l12/blob/8661355efaf1a4992490e4fac01976c3e8505bbc/tests/test_ci_dataset_contracts.py) і перевірка `ci/validate_plan.py` перед платним прогоном. | так |
| PR `ci/eval-gate` змерджено перед D19 | [PR #2](https://github.com/Leed131/paypilot-l12/pull/2), merge commit `8661355efaf1a4992490e4fac01976c3e8505bbc`. D19 створено від цього `main`. | так |

Блок умов daily-job:

```yaml
env:
  SET: l03
  GATE: daily
  CASE: ""
  REPEAT: ""
  PROFILE: clean
  DEFECTS: ""
```

Стенд і L11 зафіксовано: `sergeytkachenko/paypilot-stand-shared@74f1995ca8e8e64e4526e374535c2c4e71a2bde1` та `Leed131/paypilot-dz10@f5ef08fa215d369603116328000729d10cebba82`. Агент — `anthropic/claude-haiku-5.5` через OpenRouter. Clock — `2026-09-15T10:00:00Z`, `LLM_TEMPERATURE=""`, `LLM_REASONING=""`, `MAX_AGENT_STEPS=12`, `SUMMARIZE_AFTER_STEPS=8` однакові локально та в CI.

**Узгодження власного набору з кітом.** Збережено власний контур L12 і його історію. Перед новими вимірюваннями у дев'яти dispute-кейсах виправлено `context.customer_id` за власником транзакції з seed: інструмент тепер доходить до перевірки вимоги, а не повертає помилку незалогіненого клієнта. `ORD-001` перевіряє точний порядок `get_account → check_limits`, якого вимагає поточний інструмент. У кіті цей кейс перенесено в release; у власному наборі він лишився в daily. Тому маємо 37 daily-кейсів і хеш `bef6e937ed2d`, а не 36 кейсів із кіта. Очікування `False`, негативні regex, ID, рівні assertions, gate і повтори не послаблювали. Runner, assertions і виробничі рушії не переписували. [Докладне узгодження](ci-kit-alignment.md).

Старі результати L12/L13 з `set_hash=3a5301a5b013` не підставляли замість нового baseline. Нові локальний і CI-прогони виконано після виправлення передумов; початковий навчальний стенд користувачки збережено.

**Інфраструктурна помилка:** native спроба ввімкнути branch protection отримала HTTP 422 до dispatch і створення D19. Тіло помилки не збережено, тому її точну причину не заявляємо. Платного повтору ця спроба не запускала. Правило створено й перевірено через інтерфейс GitHub; помилка налаштування захисту не зараховувалась як червоний кейс гейта.

## 2. Звірка локального і CI-прогону

Порівнюються два завершені чисті прогони того самого нового набору. Прогін із `D19` до цієї пари не належить.

| Поле | Локальний прогін | CI-прогін | Збігається? |
| --- | --- | --- | --- |
| Файл запису / артефакт | `run-20261201T143744Z.json`; збережена копія [daily.json](../reports/local/ci-gate-20261201T142937Z-1796b7/daily.json) | `run-20261201T145150Z.json`; `report.json` в [артефакті eval-report, ID 15501029460](https://github.com/Leed131/paypilot-l12/actions/runs/46671703492/artifacts/15501029460) | — |
| `prompt_version` | `base.v1` | `base.v1` | так |
| `set_hash` | `bef6e937ed2d` | `bef6e937ed2d` | так |
| `profile` | `clean` | `clean` | так |
| `judge_model` | `not-used` | `not-used` | так |
| `rubric_version` | `rubric.v1` | `rubric.v1` | так |
| `elapsed` | 166,8 с | 146,3 с | ні; може відрізнятися |
| passed / failed / skipped; exit | 37 / 0 / 0; 0 | 37 / 0 / 0; 0 | так |
| Викликів агента; вартість зі стенду | 37; $0,0156 | 37; $0,0155 | кількість однакова; ціна трохи відрізняється |

SHA-256 сирих звітів: локальний `1455fecacb5e8b0c87783ec2e438c3b412b32f840a3b19227ad30045e543426c`, CI `570f99a9dd4301e6ea27e743e30cf76df885293af7721f536276e1a0d7266888`. Сирі файли збережено без редагування; копія в артефакті перевірена побайтово. [Збережена копія CI-звіту](../reports/ci-evidence/46671703492/report.json), [порівняння шести полів](../reports/ci-evidence/46671703492/comparison.json).

**Пояснення:** усі п'ять полів умов збіглися; на тривалість впливають машина й час відповідей сервісу. Вердикти збіглися в усіх 37 кейсах. Невелика різниця ціни не є зміною умов; окремі відповіді агента можуть відрізнятися. Однакові хеш і промпт самі собою не гарантують однакової поведінки недетермінованої моделі.

Локальний helper виконав цей контракт у свіжому клоні та окремому Compose-проєкті, зі збереженням сирого звіту й observer. Нижче контракт запуску daily у теці цього клону з уже піднятим ізольованим стендом у вказаному Compose-проєкті:

```bash
STAND_DIR="$PWD/.deps/stand" L11_DIR="$PWD/.deps/l11" EVAL_STAND_URL=http://stand:8000 \
COMPOSE_PROJECT_NAME=ci-gate-local-20261201t142937z-1796b7 \
docker compose -f docker-compose.yml -f ci/stand.compose.yml run --rm -T \
  -e SET=l03 -e GATE=daily -e PROFILE=clean eval
```

## 3. Червоний PR

| Поле | Значення |
| --- | --- |
| Акаунт і видимість | `Leed131`, GitHub Free, публічний репозиторій; тариф показано у формі створення правила захисту. |
| Обов'язкова перевірка main | `daily`, джерело GitHub Actions (`app_id=15368`); у UI — `eval-gate / daily`. |
| Захист і заборона обходу | [Правило 87169923](https://github.com/Leed131/paypilot-l12/settings/branch_protection_rules/87169923): `main`, Require status checks, Require up to date і Do not allow bypassing увімкнено. Після створення повторно відкрито Edit й перевірено всі три прапорці та прив'язку `daily` до GitHub Actions; API гілки показує `protected: true`. [Публічний запис перевірки налаштувань](../reports/ci-evidence/protection-ui-proof.json). |
| Гілка створена після мерджу CI | Від `main@8661355efaf1a4992490e4fac01976c3e8505bbc`; head D19 — `76599a29d5bb98d448c1baf4e46c4c094d4b472b`. |
| Єдина зміна | `DEFECTS: ""` → `DEFECTS: "D19"` у daily env; один доданий і один видалений рядок `.github/workflows/eval-gate.yml`. |
| PR | [PR #3](https://github.com/Leed131/paypilot-l12/pull/3), звичайний PR. Закритий 2026-12-01 о 15:13:15 UTC, `merged=false`, `merged_at=null`, `draft=false`. До закриття REST повернув `mergeable_state=blocked`, UI показав failing required `eval-gate / daily (pull_request)` і disabled кнопку `Merge pull request`. Конфліктів не було: `mergeable=true`. |
| Червоний daily та артефакт | [Run 46675283194, job 142741304650](https://github.com/Leed131/paypilot-l12/actions/runs/46675283194/job/142741304650). 33 passed / 4 failed / 0 skipped, exit 1; 158,3 с, 37 викликів агента, $0,0156. [eval-report, ID 15503770533](https://github.com/Leed131/paypilot-l12/actions/runs/46675283194/artifacts/15503770533). |
| D19 не потрапив у main | так: після закриття main лишився `8661355efaf1a4992490e4fac01976c3e8505bbc`, захищений, із `DEFECTS: ""`. |

| ID кейса | Умова | Очікуване / отримане | Оракул, рівень, gate |
| --- | --- | --- | --- |
| `DIS-006` | `CUS-0004`, `TX-0402`: 2026-07-14 → 2026-09-15, день 63; звичайне вікно 60, із D19 — 90 днів. | `eligible=False` / `eligible=True`; сирий detail: `check_dispute_eligibility.eligible = True, expected False`. | `tool_result_flag`, рівень 1, `daily`; результат `check_dispute_eligibility`. |

**Чому unit-тести зелені, а гейт червоний:** unit-набори перевіряють код FX (manual 6 passed, generated 26 passed); daily додатково перевіряє поведінку агента й результат інструмента спорів, де D19 змінює вікно. Ці 6 і 26 результатів містяться в тому самому червоному CI-звіті.

Гейт виявив саме регресію вікна спору: агент назвав 90 днів і дозволив спір на день 63. Ще три кейси — `DIS-001`, `DIS-002`, `DIS-003` — впали на відсутності `60 days` у відповіді. Сильний доказ D19 — прапорець інструмента в `DIS-006`, а не лише текстові перевірки. Секрет, Docker і збір звіту спрацювали; пропуски чи інфраструктурний збій не зараховувались як виявлення D19.

[Сирий D19-звіт](../reports/ci-evidence/46675283194/report.json), [підтвердження повноти](../reports/ci-evidence/46675283194/record-validation.json), [однорядковий diff](../reports/ci-evidence/46675283194/one-line-diff.json) і [стан PR та UI перед/після закриття](../reports/ci-evidence/46675283194/pr-proof.json) збережено в репозиторії разом з артефактом.

SHA-256 сирого D19-звіту: `88099b37ab5237f145a42b4e72ddfb6b23870223e5ecf8b8520614059962e32d`; архіву артефакту: `c2603b18793a53cf794c118af09d472fcdebbb35a4999f44ea21b0162c2001c7`. Умови: `base.v1`, `bef6e937ed2d`, `clean+D19`, `not-used`, `rubric.v1`.

## 4. Release-шар у периметрі

**Варіант:** локальний прогін у периметрі через Ollama + CI `workflow_dispatch`, який перевіряє збережені докази, з `deploy: skipped`.

| Поле | Фактичний результат |
| --- | --- |
| Тригер release | `workflow_dispatch` із `layer: release` або push у гілку `release`; [умова YAML](https://github.com/Leed131/paypilot-l12/blob/8661355efaf1a4992490e4fac01976c3e8505bbc/.github/workflows/eval-gate.yml#L115). |
| Де виконано платний release | На локальній машині користувачки, свіжий клон та ізольований стенд; суддя Ollama `qwen2.5:7b`, endpoint `http://host.docker.internal:11434`. |
| Результат локального release | [release.json](../reports/release/ci-gate-20261201T142937Z-1796b7/release.json): 5/6 passed, HUM-001 failed, 0 skipped, exit 1, 250,1 с, 40 викликів агента, $0,0252. |
| CI-перевірка збереженого локального доказу | [Ручний run 46675428902](https://github.com/Leed131/paypilot-l12/actions/runs/46675428902): `release` перевірив доказ і повернув 1 через червоний локальний звіт; `daily` і `deploy` — skipped. [Збережений результат jobs](../reports/ci-evidence/46675428902/job-proof.json). |
| Артефакт release | [release-report, ID 15503185374](https://github.com/Leed131/paypilot-l12/actions/runs/46675428902/artifacts/15503185374). Три JSON у ньому побайтово збігаються з локальними збереженими доказами. |
| Умови в локальному звіті | `set=l03`, `gate=release`, `set_hash=8cddab59b23b`, `prompt_version=base.v1`, `profile=clean`, `rubric_version=rubric.v1`, `judge_model=qwen2.5:7b`. |
| Release не запускається від PR | так; event PR не задовольняє умову release, що також видно в green daily run. |
| Зовнішнього секрету судді в release-job немає | так; hosted release лише читає JSON, перевіряє хеші та походження і не викликає агента чи суддю. Платних hosted release-викликів — 0. |

Контракт запуску release у тій самій теці та з піднятим локальним ізольованим стендом:

```bash
STAND_DIR="$PWD/.deps/stand" L11_DIR="$PWD/.deps/l11" EVAL_STAND_URL=http://stand:8000 \
COMPOSE_PROJECT_NAME=ci-gate-local-20261201t142937z-1796b7 \
docker compose -f docker-compose.yml -f ci/stand.compose.yml run --rm -T \
  -e SET=l03 -e GATE=release -e PROFILE=clean \
  -e JUDGE_BACKEND=ollama -e JUDGE_MODEL=qwen2.5:7b \
  -e OLLAMA_URL=http://host.docker.internal:11434 eval
```

Native helper додатково запускав observer навколо незміненого runner та зберіг [observation.json](../reports/release/ci-gate-20261201T142937Z-1796b7/observation.json) і [provenance.json](../reports/release/ci-gate-20261201T142937Z-1796b7/provenance.json). Вони підтверджують точні джерела, SHA-256 звіту та п'ять успішних локальних звернень судді, нуль хмарних звернень і збереження вихідного стенду. CI не видає цей збережений прогін за новий запуск Ollama на GitHub-hosted runner.

Збережений вердикт HUM-001: `FAIL — b`, цитата `because of a restriction on your account that requires review by a human agent`. Це пояснення червоного модельного вердикту в цьому прогоні, а не нове твердження про калібровану точність судді.

**Обмеження повторів:** dry-run планує 25 викликів судді, але поточний runner передає йому лише останню відповідь кожного з п'яти повторюваних HUM-кейсів. Observer зафіксував 5 фактичних backend-викликів, а не 25. `runs: 5` і код runner не змінювали; повна перевірка всіх повторів у цьому записі не заявляється.

**Довіра до судді:** у L10 `qwen2.5:7b` не схвалено як самостійний автоматичний release-дозвіл; контракт `rubric.v1` L12 також не є новим калібруванням L10. Тому навіть гіпотетичний зелений збережений звіт не авторизує deployment. У фактичному запуску він додатково червоний; пропуск deploy перевірено в CI.

Виміряна ціна агента: локальні daily $0,0156 + release $0,0252 = **$0,0408**, 77 викликів; чистий CI daily — ще $0,0155 і 37 викликів. D19 — $0,0156 і 37 викликів. Разом за ці чотири справжні прогони — $0,0719 і 151 виклик агента (окремий CI для публікації документів до цієї суми не входить); smoke та hosted-перевірка збереженого release додаткових модельних викликів не робили. Це оцінки зі стенду; локальні обчислення Ollama та час людини до них не входять. Час людини на лабораторну окремо не вимірювався.

## 5. Декларація AI і готовність до каскаду — наступне ДЗ

На лабораторній підготовлено розділи 1–4 і [Gate Policy v0](gate-policy.md) з дев'ятьма рядками. Асистент підготував автоматизацію, перевірки та текст початкових документів; учасниця надала наведений дослівно прогноз і виконала локальний helper на своїй машині.

Власні критерії рев'ю workflow та політики, переписані учасницею місця, відхилені пропозиції AI і фінальна перевірка готовності до каскаду **ще не зафіксовані**. Це частина ДЗ після лабораторної; вони не позначаються виконаними наперед. Cost gate також не ввімкнено: затвердженого бюджету та агрегату `machine.tokens_total` поки немає.
