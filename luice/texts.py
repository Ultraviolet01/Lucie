"""What Lucie says. Plain text with **bold** headings; each channel turns that into its own formatting."""

ASK_NAME = ("Hi, I'm Lucie 👋 I help you turn what you've learned into real opportunities: a strong profile, "
            "proposals that get replies, matching jobs with links, daily updates and interview practice.\n\n"
            "There's no sign-up, just a short chat. I remember what you tell me so I can help you properly. "
            "Send \"privacy\" to see what I keep, or \"reset\" to delete it all.\n\nWhat's your name?")
WELCOME = (
    "Welcome! Here is everything you can do with me, and what each command does:\n\n"
    "**Jobs and startups**\n"
    "- /find: real jobs that match you, with links (/find more for new ones, /last for the last list)\n"
    "- /startups: startups that just announced pre-seed or seed funding, picked for your skills\n"
    "- /daily 08:00: new matches every morning\n\n"
    "**Writing for you**\n"
    "- /proposal 1: an application message for job 1, like a cover letter\n"
    "- /email 1: a cold email to the company behind job 1, after I read their website. It reaches a company directly, "
    "even with no job posted\n"
    "- /portfolio: the link I may put in your emails\n\n"
    "**Growing**\n"
    "- /skills: skills to learn to keep up in your field\n"
    "- /cvtips: how to make your CV stronger (send your CV for a full review)\n"
    "- /practice: a mock interview, with a score out of 10 at the end\n"
    "- /applied 1: tell me you applied to job 1\n\n"
    "**You**\n"
    "- /profile, /update, /privacy and /reset (deletes everything I know about you)\n\n"
    "You can also just talk to me in your own words. Now, let me meet you.")
ASK_INTRO = ("Nice to meet you, {name}! In one message, tell me:\n"
             "- what you studied or trained in\n- your skills\n- the work you want (for example remote design "
             "gigs, or a data internship)\n\nOr send your CV as a PDF or Word file. I only keep the profile I build "
             "from it, never the file.")
ASK_PLACE = "Last question: which city and country are you in, and are you open to remote work? (e.g. \"Ilorin, Nigeria, yes remote\")"
ASK_MORE = ("Tell me a bit more, {name}, so I can find the right jobs: what you studied or trained in, your skills, "
            "and the kind of work you want. Or send your CV as a PDF or Word file.")
LINK_ONLY = "I can't open links, so I can't read that. Send your CV as a PDF or Word file, or paste its text here."
FINISH_SETUP = "Let's finish setting you up first, it only takes a minute."
ASK_NAME_AGAIN = "What should I call you? Just your name, for example \"Ada\"."
PROFILE_READY = "Thanks! Here's your tailored profile:"
NEXT_STEPS = ("What next? Send \"find\" to see jobs that match you, or \"daily 08:00\" to get new matches every morning.\n\n"
              "Send \"help\" any time to see everything I can do.")

MENU = (
    "Here's everything I can do. Type a command, or just tell me what you need in your own words.\n\n"
    "**Jobs**\n"
    "- \"find\": jobs that match your profile\n"
    "- \"find data analyst internship\": search for something specific\n"
    "- \"find 10\": up to 10 jobs. \"find more\": new matches only. \"last\": the last list again\n"
    "- \"daily 08:00\": new matches every morning. \"daily off\" stops them\n\n"
    "**Startups and skills**\n"
    "- \"startups\": startups that announced bootstrapping, pre-seed or seed funding in the last 5 days, picked for your skills. "
    "They are numbered S1, S2 ...: \"email s1\" writes to one of them\n"
    "- \"skills\": skills people in your field have that you could add\n"
    "- \"cvtips\": how to make your CV stronger. Send your CV and I'll review it\n\n"
    "**Writing to a job**\n"
    "Every job I send has a number. Use it to pick the job:\n"
    "- \"proposal 1\": an application message for job 1, like a cover letter\n"
    "- \"email 1\": a short cold email to the company behind job 1, after I read their website. It reaches a company "
    "directly, even with no job posted\n"
    "- \"applied 1\": tell me you applied to job 1\n"
    "- \"portfolio\" and a link: the link I put in your emails\n\n"
    "**Your profile**\n"
    "- \"profile\": see your tailored profile. \"profile redo\" rewrites it\n"
    "- \"/update I also know React\": tell me something new\n"
    "- Send your CV (PDF or Word) any time to refresh your profile\n\n"
    "**Practice**\n"
    "- \"practice interview\": a mock interview. You can also practise client, salary or networking. \"end\" finishes\n\n"
    "**Settings**\n"
    "- \"timezone Africa/Lagos\": set your time zone\n"
    "- \"privacy\": what I keep about you\n"
    "- \"forget me\": delete everything I know about you"
)

COMMANDS = [
    ("start", "Say hi and set up your profile"),
    ("find", "Find jobs that match you"),
    ("last", "Show the last list of jobs again"),
    ("startups", "Startups that just announced funding, picked for you"),
    ("skills", "Skills to learn to keep up in your field"),
    ("cvtips", "How to make your CV stronger"),
    ("profile", "See what Lucie knows about you"),
    ("proposal", "Write a proposal for a job, e.g. /proposal 1"),
    ("email", "Write a cold email, e.g. /email 1"),
    ("portfolio", "Write a portfolio blurb"),
    ("practice", "Practise an interview or client call"),
    ("daily", "Get matches every day, e.g. /daily 08:00"),
    ("applied", "Mark jobs you applied to"),
    ("timezone", "Set your time zone"),
    ("privacy", "See what Lucie keeps"),
    ("help", "See everything Lucie can do"),
    ("reset", "Delete everything Lucie knows about you"),
]


def command_list() -> str:
    """The commands and what each does, one per line. Telegram turns each /command into a tap."""
    lines = [f"/{name} — {text}" for name, text in COMMANDS]
    return "**Lucie commands**\n" + "\n".join(lines)


PRIVACY = (
    "Your privacy:\n"
    "- I keep your profile (name, background, skills, the work you want, location), your settings, the jobs I've "
    "shown you, the ones you tell me you applied to, and your recent messages, so I can help you over time.\n"
    "- When you send a CV I read it once to build your profile and review. I don't keep the file or its full text, only the short review (skills and tips) so you can ask for it again.\n"
    "- To write replies, your messages, profile and CV text are sent to an AI service ({providers}). A backup service "
    "is used only if the main one is busy. Please don't send ID numbers, bank details or passwords.\n"
    "- When I write a cold email I open the startup's website, and the job listing, from my server to read about "
    "them. I never send anything to them: the email is yours to send.\n"
    "- Chat messages are deleted automatically after {days} days.\n"
    "- Send \"reset\" or \"forget me\" any time to delete everything I know about you."
)

RESET_ASK = ("This deletes your profile, history and settings, and nothing is deleted yet. "
             "Tap /reset_confirm to go ahead, or ignore this message to keep everything. "
             "(You can also send \"{word} confirm\".)")
RESET_DONE = "Done. I've deleted everything I knew about you. Send \"start\" any time to begin again."
TOO_FAST = "You're sending messages very fast. Please wait a minute and try again."
EMPTY = "I can only read text and CVs (PDF or Word) for now. Send \"help\" to see what I can do."
BUSY = "Sorry, my AI brain is busy right now (free-tier limit). Please try again in a minute."
FAILED = "Sorry, something went wrong on my side. Please try again."

NO_JOBS = "I couldn't find matching jobs right now. Try a more specific search, like \"find junior data analyst\", or check back later."
NO_MORE = "No new matches since last time. Send \"last\" to see the last list again, or try \"find\" with a different search, like \"find remote design internship\"."
SEARCHING = "Searching, one moment..."
JOBS_FOOTER = ("Reply \"proposal 1\" for an application, \"email 1\" for a cold email to the company, "
               "or \"applied 1\" once you've applied. \"find more\" shows new matches.\n\n"
               "I can't verify these listings. Check each one before you apply, and never pay a fee to apply for a job.")
NO_BOARD = "Job search isn't set up on my side yet."
DAILY_ON = "Done. I'll send you new matches every day at {time} ({zone}). \"daily off\" stops them."
DAILY_OFF = "Daily updates are off. \"daily 08:00\" turns them back on."
DAILY_STATUS = "Daily updates: {state}. Use \"daily 08:00\" to set a time or \"daily off\" to stop."
DAILY_BAD = "Tell me the time like this: \"daily 08:00\" (24-hour clock), or \"daily off\"."
TZ_SET = "Time zone set to {zone}."
TZ_BAD = "I don't know that time zone. Use a name like \"Africa/Lagos\" or \"Europe/London\"."
TZ_STATUS = "Your time zone is {zone}. Change it like this: \"timezone Africa/Lagos\"."
APPLIED_NONE = "Tell me which job, like \"applied 1\". Send \"applied\" after you see jobs to list the ones you've applied to."
APPLIED_EMPTY = "You haven't told me about any applications yet. After you apply, send \"applied 1\" using the job's number."
APPLIED_UNKNOWN = "I don't have a job {n} from your recent results. Send \"find\" to see jobs."
APPLIED_OK = "Noted: {title} at {company}. Good luck! Send \"applied\" to see your list."
APPLIED_HEAD = "Jobs you've applied to:"

PROPOSAL_ASK = ("Which job? Send \"proposal 1\" with the job's number, or paste the job description after "
                "\"proposal\" and I'll write to that.")
PROPOSAL_UNKNOWN = "I don't have a job {n} from your recent results. Send \"find\" to see jobs, or paste the job description."
PROPOSAL_TIPS_HEAD = "Your application for {title}:"
EMAIL_ASK = ("Which company? Send \"email 1\" with a job's number, or a company's name and site: \"email Acme acme.com\". "
             "If you know the site of a numbered job's company, add it: \"email 1 acme.com\".")
EMAIL_UNAVAILABLE = "Reading company websites isn't set up on my side yet."
EMAIL_WORKING = "Reading about {company}, one moment..."
PORTFOLIO_STATUS = "Your portfolio link: {link}. Change it with \"portfolio https://...\" or remove it with \"no portfolio\"."
PORTFOLIO_NONE_SET = "You haven't given me a portfolio link. Send \"portfolio https://your-site.com\", or \"no portfolio\" and I'll say your CV is attached."
PORTFOLIO_SAVED = "Saved. I'll use {link} in your proposals and emails."
PORTFOLIO_DECLINED = "Okay, I'll say your CV is attached instead of linking a portfolio."
PORTFOLIO_BAD = "That doesn't look like a web link. Send it like \"portfolio https://your-site.com\"."

PRACTICE_KINDS_HELP = ("What would you like to practise?\n- \"practice interview\"\n- \"practice client\" (a client call)\n"
                       "- \"practice salary\" (asking for fair pay)\n- \"practice networking\" (introducing yourself)\n\n"
                       "I'll play the other side and give feedback after each answer. Send \"end\" to stop any time.")
PRACTICE_START = "Practice mode: {kind}. Send \"end\" any time to stop and get a summary.\n\n"
PRACTICE_BUSY = "You're in a practice session. Send \"end\" to finish it first, or just answer my question."
PRACTICE_ENDED = "Practice ended. Send \"practice interview\" to go again, or \"find\" for jobs."
PRACTICE_NOTHING = "Practice ended before any answers, so there's nothing to review. Send \"practice interview\" to try again."

UPDATE_ASK = "Tell me what's new, like \"/update I also know React and finished an internship at Paystack\"."
UPDATE_NOTHING = "I couldn't find anything new to save in that. Try saying it more directly, like \"/update I know Figma\"."
UPDATE_DONE = "Saved. I'll use this from now on. Send \"profile redo\" to rewrite your profile with it."
UPDATE_LIST = "Added to your profile: {fields}."
CHAT_FALLBACK = "I'm not sure how to help with that. Send \"help\" to see everything I can do."

CV_READ = "Thanks, I've read your CV. I only keep the profile I build from it, never the file."
CV_BUSY = "You're in a practice session. Send \"end\" first, then send your CV again."
CV_UPDATED = "I've read your CV and updated your profile: {fields}. Send \"profile redo\" to rewrite your profile with it."
CV_NOTHING = "I read your CV but found nothing new to add to your profile."
CV_NOT_ENOUGH = "I need a few more lines to work with. Send your CV as a PDF or Word file, or paste its text."
CV_STORED = "[a CV file was sent; its text was read and not kept]"

DAILY_HEAD = "Good morning{name}! Here are today's new matches."

UNAPPLIED_HEAD = "Jobs from your last search that you haven't marked as applied:"
UNAPPLIED_TAIL = "(Send \"applied 1\" once you've applied. Their numbers still work for \"proposal\" and \"email\".)"
NO_LAST = "I haven't shown you any jobs yet. Send \"find\" to see some."

CHECKIN_SENT = "Well done! I've noted it. Send \"find\" for more jobs, or \"practice interview\" to get ready for replies."
CHECKIN_NO = "No problem, there's no rush. Send \"find\" whenever you want fresh jobs, or \"proposal 1\" to write to one of them."

EMAIL_SITE_ASK = ("What's {company}'s website? Send the address (for example acme.com). If you don't know it, send \"skip\" and "
                  "I'll ask you for a few lines about them instead.")
EMAIL_ABOUT_ASK = ("No problem. Paste a few lines about {company}: what they do, or the job post. I'll write from that, and I "
                   "won't add anything that isn't in it. Send \"cancel\" to stop.")
EMAIL_ABOUT_SHORT = "That's a bit short. Paste a few more lines about {company}, or send \"cancel\"."
EMAIL_LEFT = "Okay, I've left that email."
PLACE_ASK = "To find jobs near you I need to know where you are. Which city and country are you in?"
PLACE_BAD = "I couldn't tell where that is. Send it like \"Ilorin, Nigeria\", or \"cancel\"."
PLACE_SAVED = "Thanks, I've saved {place}. Searching now..."

NO_FUNDING = "I can't read startup news right now. Try again a bit later."
NO_STARTUPS = "I didn't find any startups announcing bootstrapping, pre-seed or seed funding in the last {days} days. Try again tomorrow."
NO_MORE_STARTUPS = "That's all the new startups I found. Try again tomorrow."
NO_STARTUP_FIT = ("I found {n} startups that announced pre-seed or seed funding in the last {days} days, but none look like a close "
                  "fit for your skills. Send \"startups all\" to see them anyway.")
STARTUPS_HEAD = "Startups that announced bootstrapping, pre-seed or seed funding in the last {days} days, picked for your skills:"
STARTUPS_HEAD_ALL = "Startups that announced bootstrapping, pre-seed or seed funding in the last {days} days (not filtered for you):"
STARTUPS_FOOTER = ("These come from news articles and I haven't verified them. Funding does not mean they are hiring, so the best way "
                   "in is a cold email: send \"email s1\" (use the startup's number) and I'll read their website and write it. "
                   "\"startups more\" shows newer ones.")

CV_REVIEW_HEAD = "Here is what I noticed in your CV."
CV_REVIEW_TAIL = ("Send \"skills\" or \"cvtips\" any time to see this again, and \"startups\" for startups that just announced "
                  "funding and could use your skills.")
SKILLS_NEED_PROFILE = "Tell me a bit about your background and skills first, or send your CV, and I'll show you what to learn next."
SKILLS_FAILED = "I couldn't work that out just now. Try again in a minute."
SKILLS_TAIL = "Send your CV to get advice on the CV itself, or \"startups\" to see startups that could use your skills."
CVTIPS_NONE = "Send me your CV as a PDF or Word file and I'll tell you how to make it stronger and which skills to add."
CVTIPS_TAIL = "Send an updated CV any time and I'll look again."
