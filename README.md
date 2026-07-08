# Vagas App

Gerenciador de busca de emprego com scraping, análise IA e geração de material de candidatura.

## Instalação

```bash
cd vagas-app
pip install -r requirements.txt
```

## Configuração

```bash
cp .env.example .env
```

Edite o `.env` com suas chaves:

| Variável | Descrição |
|---|---|
| `OPENAI_API_KEY` | Para análise de match (gpt-4o-mini) |
| `ANTHROPIC_API_KEY` | Para geração de material (Claude) |
| `CV_PATH` | Caminho para o cv.pdf (default: `../cv.pdf`) |
| `KEYWORDS` | Keywords de busca, separadas por vírgula |
| `LOCATIONS` | Localidades, separadas por vírgula |

O `cv.pdf` deve estar na pasta pai (`Curriculo/cv.pdf`). Ajuste `CV_PATH` se necessário.

## Uso

```bash
python main.py
```

O browser abre automaticamente em http://localhost:8000.

## Funcionalidades

- **Busca automática** a cada 6 horas em LinkedIn, Indeed, Gupy e Infojobs
- **Análise de match** com OpenAI (gpt-4o-mini) — score 0-100, keywords, gaps
- **Geração de material** com Claude — summary, mensagem LinkedIn, email
- **Kanban** com drag & drop entre status
- **Dashboard** com métricas de candidatura

## Notas sobre scraping

Sites como LinkedIn bloqueiam scraping automaticamente. Se uma fonte falhar, o app continua com as demais e loga o erro. Para vagas do LinkedIn, use a funcionalidade "Adicionar Vaga" manualmente após encontrar no site.

O Gupy tem API pública e costuma funcionar bem. Indeed e Infojobs variam.
