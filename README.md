# Lucie

Lucie is a personalised AI career assistant that lives in a chat app. It is for people who have just finished
school or skills training and want their first opportunities: it remembers who you are, then finds matching jobs
and just-funded startups, writes applications and cold emails, reviews your CV, runs practice interviews and sends
a daily list of new matches, all picked and written for your own skills and goals.

Everything here was written from scratch. It talks to Telegram, and to WhatsApp as a pilot; the core does not know
anything about either, so a chat app is a thin layer on top (see `luice/channels/`).

## What it does

| You send | Lucie does |
|---|---|
| a name, a short introduction (or your CV as PDF/Word), your city | builds your profile |
| `find`, `find junior data analyst`, `find 10`, `find more`, `last` | shows numbered jobs with a link and why each fits; `find more` shows only new ones; `last` shows the previous list again |
| `startups`, `startups all`, `startups more` | startups that announced bootstrapping, pre-seed or seed funding in the last 5 days (read from news feeds, `FUNDING_FEEDS`), picked for your skills, each with the article link. Funding is not a job post, so use `email s1` to write to one (startups are numbered S1, S2, apart from the job numbers) |
| your CV (PDF/Word) | a review straight after it is read: skills people in your field have that you could add (counted from current listings when there are enough), skills you may already have but did not list, and how to make the CV stronger. `skills` and `cvtips` show them again |
| `proposal 1` | writes an application for job 1 |
| `email 1`, `email 1 acme.com`, `email Acme acme.com`, `email Acme` | reads the company's site, shows what it learned, writes a cold email. For a company that is not in a job list it asks for the site, or for a few lines about them |
| `portfolio https://...`, `no portfolio` | sets the one link Lucie may put in your emails |
| `applied 1`, `applied` | records and lists the jobs you applied to |
| `daily 08:00`, `daily off`, `timezone Africa/Lagos` | daily new matches, in your own time zone |
| `practice interview` (also `client`, `salary`, `networking`), `end` | a practice round with feedback after each answer |
| `/update I also know React` | adds new facts to your profile |
| `profile`, `profile redo` | shows or rewrites your tailored profile |
| `privacy`, `reset` / `forget me` | explains what is kept, deletes everything |
| anything else | a career-coach answer that knows your profile. If you clearly ask ("I want a remote data job", "write one for the first job", "send me jobs at 7:30") it runs the matching command for you |

### Proposal or email?

| | `proposal 1` | `email 1` |
|---|---|---|
| For | a job someone has posted | a company, even one with no job posted (a startup you want to reach directly) |
| Reads | the job listing text | the company's own website first (up to about a dozen pages) |
| Writes | an application message, like a cover letter, 150 to 220 words | a short cold email that names their project and ties it to your skills |
| Best when | you are applying to a listing | you want a startup to notice you |

Both work with a startup from `startups` (`proposal s1`, `email s1`). Lucie never sends anything: you copy it and send it yourself.

A new person's first message (`hi` or `/start`) starts with this list of commands and what each does, then Lucie introduces itself and asks for a name.

Lucie also checks in, at most once a day and never at night or while you are chatting: "Did you apply to any of the jobs I sent you?" and "How did it go with your proposal?". Reply `applied 1`, `none`, `sent` or `not yet`.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # fill in a model and, for Telegram, a bot token
python -m luice chat        # talk to it in the terminal
python -m luice             # run the Telegram bot (needs TELEGRAM_BOT_TOKEN)
```

Docker: `docker build -t luice .` then `docker run --env-file .env -v luice-data:/data luice`.

Settings are in `.env.example`. The language model is any service with an OpenAI-style `/chat/completions`
endpoint; list up to eight as `LLM_1_*` to `LLM_8_*` and Lucie fails over to the next when one is busy or down.

## Deploy on Fly.io

The bot only makes outgoing connections, so it needs no public port. It must run as exactly one always-on
machine, because the database is a file on that machine's volume.

GitHub builds the Docker image on every push to `main` that changes the code (`.github/workflows/image.yml`) and
publishes it to `ghcr.io/ultraviolet01/luice`. The image holds no secrets, so the package is public. Fly then runs
that image, with no local build.

First time only:

```bash
fly apps create luice-bot                      # use your own free name, and put it in fly.toml
fly volumes create luice_data --size 1 --region lhr --app luice-bot
fly secrets set --app luice-bot TELEGRAM_BOT_TOKEN=... LLM_1_NAME=... LLM_1_API_KEY=... LLM_1_BASE_URL=... LLM_1_MODEL=...
```

Every deploy (use the commit's tag to be sure Fly picks up the new image):

```bash
fly deploy --image ghcr.io/ultraviolet01/luice:<commit-sha> --ha=false --app luice-bot
```

Add more models as `LLM_2_*`, `LLM_3_*` and other settings from `.env.example` with `fly secrets set`. Keys go in
secrets only, never in `fly.toml`. Model names change often:
if the start-up log shows `AI check ... FAILED`, check the name against the provider's current model list.

### WhatsApp (pilot)

Live on a spare number, and off by default in your own copy. Lucie links to one WhatsApp account as a linked device, the way WhatsApp Web does, using the
unofficial Baileys library in `whatsapp/`. No WhatsApp API key is needed, but WhatsApp can restrict a number that
runs a bot, so use a spare number, not your own.

1. Set `WHATSAPP_ENABLED=1` and `WHATSAPP_PAIRING_NUMBER` (the number to link, digits only, with country code).
   On Fly: `fly secrets set WHATSAPP_ENABLED=1 WHATSAPP_PAIRING_NUMBER=234...`, then deploy.
2. Read the pairing code from the log (`fly logs`, look for "WhatsApp pairing code").
3. On that phone: WhatsApp > Linked devices > Link a device > Link with phone number instead, and type the code.

The login is kept in `/data/whatsapp-auth`, on the same volume as the database, so deploys and restarts keep it.
Treat that folder like a password: anyone who can read it can use the account. The QR code is never printed. If the
phone removes the device, Lucie says so in the log and stops trying: delete the folder and link again. Only
one-to-one chats are answered; groups and Status are ignored. Messages go out with a short pause between them.
Commands are typed on WhatsApp (there are no buttons or tappable commands).
The official route, Meta's WhatsApp Cloud API, is planned as the next step (see the Roadmap).

### Backups

Fly takes snapshots of the volume automatically. To list them, and to restore one into a new volume (then point the
machine at it), use:

```bash
fly volumes snapshots list <volume-id> --app luice-bot
fly volumes create luice_data --snapshot-id <snapshot-id> --region lhr --app luice-bot
```

This restore has not been rehearsed yet, so try it once on a spare volume before you rely on it.

## Tests

```bash
python -m unittest discover -s tests
```

All tests run offline: HTTP is faked, and nothing needs a key.

## How it is built

- `luice/core.py` receives text (or a file) from a channel and returns replies. It limits message rate, handles one
  message per person at a time, and routes to a feature in `luice/features/`.
- `luice/commands.py` tells a command from an ordinary sentence. "find me a way to learn SQL?" is a conversation.
- `luice/jobs/` gathers listings from many sources at once, caches them, matches whole words only, and lets the
  model choose from the list by number. The model never writes a link or a job detail.
- `luice/rules.py` enforces the rules in code on everything written for you: no dashes, no links except your
  portfolio and the job's own, and an optional list of forbidden words.
- `luice/research/` reads a company's website safely: only public addresses, the checked address is the one
  connected to, redirects re-checked, small pages, HTML only.
- `luice/cv.py` reads a CV once; the file and its text are not kept, only the profile built from it.
- `luice/scheduler.py` sends the daily digest (retried if Telegram fails, the jobs given back if it never arrives), the
  check-ins, and deletes old messages.
- `luice/features/agent.py` lets a free-form message trigger a command. The model can only pick from a short list of
  actions and can't delete or reset anything.
- `luice/checks.py` tests each model and job source at start-up and writes the result to the log.
- `luice/store.py` is SQLite. Deleting a person removes everything stored about them.

## Privacy

Lucie stores your profile, settings, the jobs it showed you and recent chat messages (deleted after
`MESSAGE_RETENTION_DAYS`, default 30). Messages, profile and CV text are sent to the language model services you
configure. Secrets are never logged and never shown in settings output.

## Hackathon

Lucie is an entry in the [Zura Hackathon](https://www.zura.com.ng/hackathon/beta-edition) (beta edition), in the
**AI agent** track. It is an agent in the sense that matters there: it remembers each person, chooses what to do from
a short list of safe actions (search, write, review, practise), and does the work in their own chat app.

## License

MIT. See [LICENSE](LICENSE).

## Roadmap

What is live today is Telegram, plus a WhatsApp pilot, in English, with SQLite on one Fly machine. This is what comes next, in order.
Nothing here is promised for a date.

**Next: make what exists more accurate and reliable**
- [ ] Rehearse restoring a volume snapshot on a spare volume, and write down what worked
- [ ] Check that startup funding announcements are real and new: the startup named, the stage, the date
- [ ] Test jobs and funding results against more real searches, and tune the ranking
- [ ] Automatic dependency and secret scanning in CI
- [ ] Add a repository description and Telegram screenshots to this page

**Then: reach more people**
- [ ] WhatsApp pilot (live on a spare number: profile, CV upload, jobs, startups, proposals, practice, and the login survives deploys). Still to do: try daily updates there
- [ ] WhatsApp through Meta's official Cloud API, planned soon after the pilot: a verified business number and approved message templates, so the number cannot be banned and it is safe to open to many people
- [ ] More job boards and startup news sources, tuned by country
- [ ] More languages. Only English is supported today, and Pidgin and Yorùbá are not validated

**Later: understand people better**
- [ ] Semantic job matching as an extra ranking signal, next to the current keyword matching
- [ ] A structured CV score (relevance, achievements, readability, ATS)
- [ ] OCR for scanned CVs and image-based documents
- [ ] A tool registry for the AI agent, with argument checks, permissions and an audit log
- [ ] One name everywhere: the code, image and Fly app still say `luice`

**Done**
- [x] Telegram, job search across many boards, proposals, cold emails with company research
- [x] CV review, skills gap and CV tips, funded startups from the last 5 days
- [x] Mock interviews with a score out of 10, daily matches, check-ins
- [x] Future-dated, malformed-date and wrongly labelled (on-site/hybrid) listings handled
- [x] Reset with a tappable confirmation, and documented snapshot restore
