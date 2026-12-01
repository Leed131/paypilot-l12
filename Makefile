# Обгортка для bash / macOS / Linux. Головна форма — docker compose (див. README).
#   make eval                       = docker compose run --rm eval
#   make eval SET=l12 DEFECTS=D26   змінні передаються в контейнер
#   make dry-run
#   make compare A=reports/run-…json B=reports/run-…json
export SET GATE CASE PROFILE DEFECTS JUDGE_MODEL JUDGE_BACKEND OLLAMA_URL

.PHONY: eval dry-run compare release
eval:
	docker compose run --rm eval

dry-run:
	docker compose run --rm eval --dry-run

compare:
	docker compose run --rm eval --compare $(A) $(B)

# Локальна Ollama: цей запуск не є дозволом на автоматичний deploy.
release:
	docker compose run --rm -e SET=l03 -e GATE=release -e PROFILE=clean -e DEFECTS= -e REPEAT= -e JUDGE_BACKEND=ollama -e JUDGE_MODEL=$${JUDGE_MODEL:-qwen2.5:7b} -e OLLAMA_URL=$${OLLAMA_URL:-http://host.docker.internal:11434} eval
