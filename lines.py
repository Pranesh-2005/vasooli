"""Every sentence the AI says about money. Fixed text; code fills in the figures."""

from datetime import date

import lines_regional as regional
from rules import Invoice

MONTHS = {
    "hi-IN": "जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    "ta-IN": "ஜனவரி பிப்ரவரி மார்ச் ஏப்ரல் மே ஜூன் ஜூலை ஆகஸ்ட் செப்டம்பர் அக்டோபர் நவம்பர் டிசம்பர்".split(),
    "en-IN": "January February March April May June July August September October November December".split(),
}
DAYS = {
    "hi-IN": "सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार".split(),
    "ta-IN": "திங்கட்கிழமை செவ்வாய்க்கிழமை புதன்கிழமை வியாழக்கிழமை வெள்ளிக்கிழமை சனிக்கிழமை ஞாயிற்றுக்கிழமை".split(),
    "en-IN": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(),
}

LINES = {
    "hi-IN": {
        "greeting": "नमस्ते, मैं {seller} की तरफ़ से AI असिस्टेंट बोल रही हूँ। यह कॉल रिकॉर्ड हो रही है। क्या मेरी बात {buyer} जी से हो रही है?",
        "identity_again": "मैं {seller} की AI असिस्टेंट हूँ। मुझे सिर्फ़ {buyer} जी से बात करनी है। क्या आप {buyer} जी बोल रहे हैं?",
        "due": "धन्यवाद {buyer} जी। {goods} का {balance} का बिल {bill_due} को देना था। आप यह कब तक दे पाएँगे?",
        "ask_date": "ठीक है। आप किस तारीख को दे पाएँगे?",
        "ask_full": "ठीक है। क्या आप पूरे {balance} देंगे?",
        "confirm": "मैं दोहरा देती हूँ: {amount}, {date} को। क्या यह सही है?",
        "ask_again": "कोई बात नहीं। आप बताइए, कितने रुपये और किस दिन दे पाएँगे?",
        "too_much": "बिल में सिर्फ़ {balance} बाकी हैं। आप इसमें से कितना देंगे?",
        "too_late": "यह तारीख काफ़ी आगे की है, इसलिए मैं दुकान के मालिक को बता दूँगी। वे आपसे बात करेंगे। धन्यवाद।",
        "saved": "धन्यवाद {buyer} जी। मैंने {date} को {amount} नोट कर लिया है। नमस्ते।",
        "repeat": "माफ़ कीजिए, मैं ठीक से समझ नहीं पाई। क्या आप फिर से बता सकते हैं?",
        "dispute_ask": "अच्छा, मैं समझ गई। अभी पैसों की बात नहीं करूँगी। बिल में क्या दिक्कत है, बताइए?",
        "dispute_saved": "मैंने आपकी बात नोट कर ली है। दुकान के मालिक आपसे इस बारे में बात करेंगे। धन्यवाद।",
        "paid_noted": "अच्छा, धन्यवाद। मैंने नोट कर लिया है कि आपने पैसे दे दिए हैं। मालिक इसकी जाँच कर लेंगे।",
        "no_discount": "बिल कम करने का फ़ैसला मैं नहीं कर सकती, वह मालिक ही बता पाएँगे। अभी आप कितना और किस दिन दे पाएँगे?",
        "refusal": "ठीक है, मैं समझ गई। मैं मालिक को बता दूँगी, वे आपसे बात करेंगे। धन्यवाद।",
        "call_later": "ठीक है, हम बाद में बात करेंगे। धन्यवाद, नमस्ते।",
        "handoff": "ठीक है, मैं मालिक से कह दूँगी कि वे आपको खुद फ़ोन करें। धन्यवाद।",
        "wrong_person": "माफ़ कीजिए, आपको परेशान किया। नमस्ते।",
        "opt_out": "ठीक है, अब आपको AI कॉल नहीं आएगी। माफ़ कीजिए, नमस्ते।",
        "still_there": "हेलो, क्या आप सुन पा रहे हैं?",
        "goodbye": "ठीक है, धन्यवाद। नमस्ते।",
        "trouble": "माफ़ कीजिए, लाइन में कुछ दिक्कत है। हम आपसे बाद में बात करेंगे। नमस्ते।",
        "owner_will_tell": "यह बात आपको दुकान के मालिक ही ठीक से बता पाएँगे।",
        "back_to_due": "तो आप पैसे कब तक दे पाएँगे?",
    },
    "ta-IN": {
        "greeting": "வணக்கம், நான் {seller} சார்பாக பேசும் AI அசிஸ்டென்ட். இந்த கால் ரெக்கார்ட் ஆகுது. நான் {buyer} அவர்களிடம் பேசுறேனா?",
        "identity_again": "நான் {seller} கடையோட AI அசிஸ்டென்ட். {buyer} அவர்களிடம் மட்டும் தான் பேசணும். நீங்க {buyer} தானா?",
        "due": "நன்றி {buyer}. {goods} வாங்கின பில் {balance}, {bill_due} அன்னைக்கு கட்ட வேண்டியது. எப்போ கட்ட முடியும்?",
        "ask_date": "சரிங்க. எந்த தேதியில கட்ட முடியும்?",
        "ask_full": "சரிங்க. முழு தொகை {balance} கட்டுறீங்களா?",
        "confirm": "ஒரு தடவை சொல்றேன்: {amount}, {date}. இது சரியா?",
        "ask_again": "பரவாயில்லை. எவ்வளவு பணம், எந்த நாள் கட்ட முடியும்னு சொல்லுங்க?",
        "too_much": "பில்லுல பாக்கி {balance} மட்டும் தான். அதுல எவ்வளவு கட்டுறீங்க?",
        "too_late": "இந்த தேதி ரொம்ப தள்ளி இருக்கு. நான் கடை ஓனர் கிட்ட சொல்றேன், அவங்க உங்ககிட்ட பேசுவாங்க. நன்றி.",
        "saved": "நன்றி {buyer}. {date}, {amount} அப்படின்னு குறிச்சுக்கிட்டேன். வணக்கம்.",
        "repeat": "மன்னிக்கணும், எனக்கு சரியா புரியல. இன்னொரு தடவை சொல்ல முடியுமா?",
        "dispute_ask": "சரிங்க, புரியுது. இப்போ பணம் பத்தி கேக்க மாட்டேன். பில்லுல என்ன பிரச்சனைன்னு சொல்லுங்க?",
        "dispute_saved": "நீங்க சொன்னதை குறிச்சுக்கிட்டேன். கடை ஓனர் இதை பத்தி உங்ககிட்ட பேசுவாங்க. நன்றி.",
        "paid_noted": "சரிங்க, நன்றி. நீங்க பணம் கட்டிட்டதா குறிச்சுக்கிட்டேன். ஓனர் சரி பார்த்துக்குவாங்க.",
        "no_discount": "பில்லை குறைக்கறது என்னால முடிவு பண்ண முடியாது, ஓனர் தான் சொல்லணும். இப்போ எவ்வளவு, எந்த நாள் கட்ட முடியும்?",
        "refusal": "சரிங்க, புரியுது. நான் ஓனர் கிட்ட சொல்றேன், அவங்க உங்ககிட்ட பேசுவாங்க. நன்றி.",
        "call_later": "சரிங்க, அப்புறம் பேசலாம். நன்றி, வணக்கம்.",
        "handoff": "சரிங்க, ஓனரை நேரா உங்களுக்கு போன் பண்ண சொல்றேன். நன்றி.",
        "wrong_person": "மன்னிக்கணும், உங்களை தொந்தரவு பண்ணிட்டேன். வணக்கம்.",
        "opt_out": "சரிங்க, இனிமே உங்களுக்கு AI கால் வராது. மன்னிக்கணும், வணக்கம்.",
        "still_there": "ஹலோ, நான் பேசுறது கேக்குதா?",
        "goodbye": "சரிங்க, நன்றி. வணக்கம்.",
        "trouble": "மன்னிக்கணும், லைன்ல ஏதோ பிரச்சனை. அப்புறம் பேசுறோம். வணக்கம்.",
        "owner_will_tell": "இதை கடை ஓனர் தான் சரியா சொல்ல முடியும்.",
        "back_to_due": "சரி, பணம் எப்போ கட்ட முடியும்?",
    },
    "en-IN": {
        "greeting": "Hello, I am an AI assistant calling for {seller}. This call is being recorded. Am I speaking with {buyer}?",
        "identity_again": "I am the AI assistant for {seller}, and I can only speak with {buyer}. Are you {buyer}?",
        "due": "Thank you, {buyer}. The bill of {balance} for {goods} was due on {bill_due}. When can you pay it?",
        "ask_date": "Okay. Which date can you pay on?",
        "ask_full": "Okay. Will you pay the full {balance}?",
        "confirm": "Let me repeat that: {amount}, on {date}. Is that correct?",
        "ask_again": "No problem. Please tell me how much you can pay, and on which day.",
        "too_much": "Only {balance} is left on this bill. How much of that will you pay?",
        "too_late": "That date is quite far away, so I will tell the shop owner, and they will speak with you. Thank you.",
        "saved": "Thank you, {buyer}. I have noted {amount} on {date}. Goodbye.",
        "repeat": "Sorry, I did not understand that properly. Could you say it again?",
        "dispute_ask": "I understand. I will not ask about payment now. What is wrong with the bill?",
        "dispute_saved": "I have noted what you said. The shop owner will speak with you about it. Thank you.",
        "paid_noted": "Okay, thank you. I have noted that you already paid. The owner will check it.",
        "no_discount": "I cannot decide on reducing the bill, only the owner can. How much can you pay now, and on which day?",
        "refusal": "Okay, I understand. I will tell the owner, and they will speak with you. Thank you.",
        "call_later": "Okay, we will talk later. Thank you, goodbye.",
        "handoff": "Okay, I will ask the owner to call you personally. Thank you.",
        "wrong_person": "Sorry to have disturbed you. Goodbye.",
        "opt_out": "Okay, you will not get AI calls again. Sorry for the trouble. Goodbye.",
        "still_there": "Hello, can you hear me?",
        "goodbye": "Okay, thank you. Goodbye.",
        "trouble": "Sorry, there is a problem on the line. We will talk later. Goodbye.",
        "owner_will_tell": "The shop owner is the right person to tell you that.",
        "back_to_due": "So when can you pay?",
    },
}


# A draft for the owner to read and send. Code fills it in, and nothing is sent automatically.
NOTICE = {
    "hi-IN": "नमस्ते {buyer} जी,\n\n{called} को फ़ोन पर आपने बताया था कि आप बिल नंबर {number} के {amount}, {date} तक दे देंगे। हमें यह रकम अभी तक नहीं मिली है।\n\nकृपया भुगतान कर दीजिए। अगर आपने पैसे दे दिए हैं या कोई दिक्कत है, तो हमें बताइए।\n\nधन्यवाद,\n{seller}",
    "ta-IN": "வணக்கம் {buyer},\n\nபில் எண் {number}-க்கு {amount}, {date} அன்று தருவதாக {called} அன்று போனில் சொன்னீர்கள். அந்த பணம் இன்னும் எங்களுக்கு வரவில்லை.\n\nதயவுசெய்து பணத்தை செலுத்துங்கள். ஏற்கனவே கட்டியிருந்தாலோ, ஏதாவது பிரச்சனை இருந்தாலோ எங்களிடம் சொல்லுங்கள்.\n\nநன்றி,\n{seller}",
    "en-IN": "Hello {buyer},\n\nOn our call on {called}, you said you would pay {amount} for bill {number} by {date}. We have not received this amount yet.\n\nPlease make the payment. If you have already paid or something is wrong, please tell us.\n\nThank you,\n{seller}",
}


def notice(code: str, inv: Invoice, amount: int, due: date, called: date) -> str:
    return NOTICE[code].format(seller=inv.seller, buyer=inv.buyer, number=inv.number, amount=rupees(amount),
                               date=day(code, due), called=day(code, called))


def rupees(n: int) -> str:
    head, tail = str(n)[:-3], str(n)[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ",".join([*groups, tail])


MONTHS.update(regional.MONTHS)
DAYS.update(regional.DAYS)
LINES.update(regional.LINES)
NOTICE.update(regional.NOTICE)
DAY_LAST = ("ta-IN", *regional.DAY_LAST)


def day(code: str, d: date) -> str:
    name, month = DAYS[code][d.weekday()], MONTHS[code][d.month - 1]
    return f"{d.day} {month} {d.year}, {name}" if code in DAY_LAST else f"{name}, {d.day} {month} {d.year}"


def speak(code: str, key: str, inv: Invoice, amount: int | None = None, due: date | None = None) -> str:
    return LINES[code][key].format(
        seller=inv.seller,
        buyer=inv.buyer,
        goods=inv.goods,
        balance=rupees(inv.amount),
        bill_due=f"{inv.due.day} {MONTHS[code][inv.due.month - 1]}",
        amount=rupees(amount) if amount else "",
        date=day(code, due) if due else "",
    )
