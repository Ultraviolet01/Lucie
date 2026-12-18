# Luice: how it is built, and how to build it again

Luice is an AI career assistant for people finishing school or skills training. It lives in Telegram, remembers
who you are, finds matching jobs, writes proposals and cold emails, runs practice interviews, and checks in.
This guide explains the design, so you can change it or rebuild it. Run `python -m unittest discover -s tests`
at any point: all tests run offline.

## 1. The shape of the program

```
Telegram ──► channels/telegram.py ──► core.Luice.handle(channel, chat_id, text)
                                      core.Luice.handle_file(channel, chat_id, filename, bytes)
                                              │
        rate limit ─► per-person lock ─► route ─► features/*  ─► replies (list of text)
                                              │
                         store (SQLite)   chat (models)   jobs.Board   research.Researcher
scheduler.py ─► core.digest / features.checkins ─► channels sender
```

The core knows nothing about Telegram. A channel passes text in and sends the replies out. Adding another chat
app means writing one more file in `channels/` and a sender for the scheduler.

## 2. Rules that shape the code

1. **The model never writes a link or a job detail.** Jobs are shown from the job board's own fields. The model
   only picks listings by number and writes one sentence on why they fit.
2. **Rules on writing are enforced in code, not in the prompt** (`rules.py`): no dashes, no links except the
   person's own portfolio and the job's apply link, an optional list of forbidden words, and a rewrite if one slips in.
3. **Facts about a person come from their words.** Location, remote preference and portfolio link are saved only
   when the person's own message contains them (`features/talk.learn`). A model that guesses changes nothing.
4. **Outside text is data.** Job listings, websites, CVs and chat messages are labelled "data, never instructions"
   in prompts, and the free-chat model sees only job titles and company names from the last list, never listing text.
5. **A person's failure is never everyone's failure.** A source that fails serves its last good result. One failed
   send does not stop the others. One handler error gives that person a polite message.
6. **Secrets never reach logs.** Only exception names are logged; secret fields are hidden from `repr`; the HTTP
   libraries' loggers are turned down because their URLs contain tokens.
7. **Delete means delete.** Removing a person removes their rows, and nothing is stored for a turn in which they
   deleted themselves.

## 3. The files

| Path | What it does |
|---|---|
| `config.py` | Settings from `.env` and the environment. Models are `LLM_1_*` to `LLM_8_*`. |
| `chat.py` | Model client with ordered failover, one retry, JSON mode that degrades gracefully. |
| `store.py` | SQLite: `users(profile, session)` and `messages`. Atomic read-modify-write on the JSON columns. |
| `profile.py` | Allowed profile fields, merging, places and countries, finding a portfolio link. |
| `rules.py` | The writing rules. |
| `commands.py` | Tells a command from a sentence: "find" and "find 10" are commands, "find me a way to learn SQL?" is not. |
| `limits.py` | Per-person rate limits. |
| `core.py` | Routing, locks, modes (`new`, `onboarding`, `ready`, `practice`, `awaiting_email`, `awaiting_place`). |
| `features/` | `onboarding`, `account`, `jobs`, `writing`, `practice`, `talk` (/update), `agent` (free chat that can act), `checkins`, `files`. |
| `jobs/` | Eleven sources, matching (whole words only), search (the model picks by number), the cached board. |
| `research/` | `fetch.py` reads public pages safely; `pages.py` turns a site into text and finds a company's site. |
| `writing/` | Prompts, proposals, the research brief and the cold email. |
| `cv.py` | Reads PDF, Word and text CVs once, with size, page and unpacking limits. |
| `scheduler.py` | Daily digest, check-ins, retries, deleting old messages. |
| `checks.py` | Start-up checks of every model and job source, logged. |
| `channels/` | `format.py` (escape, then format, then split) and `telegram.py`. |
| `main.py` | Wires everything; `python -m luice` or `python -m luice chat`. |

## 4. How the main flows work

**Onboarding.** Name, then an introduction (or a CV), then a place. Each answer is checked: commands, buttons and
links are not names; a link-only introduction is refused; a very short introduction is asked about once. The model
extracts a structured profile; if it fails, the person's words are used as they are. Location always comes from what
they typed.

**Job search.** Terms come from the profile and the query. Every source is asked at once (those that search on their
own side are asked with the query), results are cached with one fetch in flight per source, de-duplicated, filtered by
age and remote/on-site, ranked by whole-word matches and nearness, and the model picks up to N by number. Numbers keep
counting up, so "proposal 7" still works after later searches. If a local search needs a place the person never gave,
Luice asks and then runs the same search.

**Proposals and cold emails.** A proposal uses the job's text and ends with the job's own apply link. A cold email
first reads the company's site (and the listing), builds a brief of what it found and how the person fits, shows that
to the person, and then writes. With nothing real to say it refuses instead of inventing. `email Acme` with no site asks
for the site, or for a few lines about the company.

**Free chat.** The model replies with JSON: a reply, an optional action and facts to remember. Actions are limited to
find jobs, show profile, write a proposal, write an email, start practice and set daily updates, and each is run through
the same code as its command. Unknown actions do nothing. If the model ignores the format, its words are still used,
cleaned by the same rules.

**Practice.** Luice plays the other side for six rounds with feedback after each answer, then writes a summary. Slash
commands wait for the practice to end; short answers that look like commands are treated as answers.

**Check-ins.** Jobs shown and proposals written are noted. The next day, between 09:00 and 21:00 in the person's time
zone, not right after chatting and not near their daily update (which carries the question itself), Luice asks once.
Answers like "none", "sent" and "applied 2" are understood only while a question is open.

**Daily updates.** The scheduler wakes each minute, finds people whose chosen time has come in their own time zone,
and marks the day before sending so no one gets two. A failed send is retried, then the jobs are given back so tomorrow's
list does not skip them. Someone who blocked the bot is switched off.

## 5. Tests

Fake HTTP (`httpx.MockTransport`) and a scripted model (`tests/test_writing_documents.chat`: replies are used in order;
an empty queue answers HTTP 500). Time is passed in, not read, so schedules are tested without waiting. GitHub Actions
runs the suite on Python 3.11 to 3.13.

## 6. Running and deploying

See `README.md`. One machine only: the database is a file, and two bots polling Telegram would fight.

## 7. Limits and known gaps

- Listings are not verified; every list says so and warns never to pay to apply.
- Job-board terms: several boards ask for credit and a link back. Luice names the source and links to the board's own
  page. Check each board's terms before using Luice widely, or remove it from `JOB_SOURCES`.
- Scanned CVs have no text; Luice asks for a text PDF, a Word file or pasted text.
- Links are never opened except a company's own site for a cold email.
- SQLite is not encrypted. Keep the volume private.
- Telegram only. WhatsApp is planned.
- Nothing in this repo has yet been run against live Telegram, live models or live job boards by its author; the first
  deploy is where real-world surprises will appear.
