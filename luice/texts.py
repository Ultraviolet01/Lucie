"""What Luice says. Plain text with **bold** headings; each channel turns that into its own formatting."""

ASK_NAME = ("Hi, I'm Luice 👋 I help you turn what you've learned into real opportunities: a strong profile, "
            "proposals that get replies, matching jobs with links, daily updates and interview practice.\n\n"
            "There's no sign-up, just a short chat. I remember what you tell me so I can help you properly. "
            "Send \"privacy\" to see what I keep, or \"reset\" to delete it all.\n\nWhat's your name?")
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
    "- \"find more\": new matches only\n"
    "- \"daily 08:00\": new matches every morning. \"daily off\" stops them\n\n"
    "**Writing to a job**\n"
    "Every job I send has a number. Use it to pick the job:\n"
    "- \"proposal 1\": an application for job 1\n"
    "- \"email 1\": a cold email to the company behind job 1, after I read their website\n"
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

PRIVACY = (
    "Your privacy:\n"
    "- I keep your profile (name, background, skills, the work you want, location), your settings, the jobs I've "
    "shown you, the ones you tell me you applied to, and your recent messages, so I can help you over time.\n"
    "- When you send a CV I read it once to build your profile. I don't keep the file or its full text.\n"
    "- To write replies, your messages, profile and CV text are sent to an AI service ({providers}). A backup service "
    "is used only if the main one is busy. Please don't send ID numbers, bank details or passwords.\n"
    "- When I write a cold email I open the startup's website, and the job listing, from my server to read about "
    "them. I never send anything to them: the email is yours to send.\n"
    "- Chat messages are deleted automatically after {days} days.\n"
    "- Send \"reset\" or \"forget me\" any time to delete everything I know about you."
)

RESET_ASK = "This deletes your profile, history and settings. Send \"{word} confirm\" to go ahead."
RESET_DONE = "Done. I've deleted everything I knew about you. Send \"start\" any time to begin again."
TOO_FAST = "You're sending messages very fast. Please wait a minute and try again."
EMPTY = "I can only read text and CVs (PDF or Word) for now. Send \"help\" to see what I can do."
BUSY = "Sorry, my AI brain is busy right now (free-tier limit). Please try again in a minute."
FAILED = "Sorry, something went wrong on my side. Please try again."
