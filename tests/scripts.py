"""What the simulated buyers say, and the call scenarios built from it.

`promise` is always ₹20,000 next Friday and `change` is ₹15,000 instead.
"""

VOICES = {
    "hi-IN": "shubh_hi_customer", "ta-IN": "arun_ta_customer", "en-IN": "shubh_en_recovery",
    "te-IN": "srinath_te_customer", "kn-IN": "darshan_kn_customer", "ml-IN": "sreejith_ml_customer",
    "mr-IN": "nilesh_mr_conversation", "gu-IN": "bhavik_gu_conversation", "bn-IN": "arnab_bn_conversation",
    "pa-IN": "jaspal_pa_banking", "od-IN": "ashis_or_customer",
}

SAY = {
    "hi-IN": {
        "hello": "हाँ जी, मैं रवि बोल रहा हूँ।",
        "promise": "मैं बीस हज़ार रुपये अगले शुक्रवार को दे दूँगा।",
        "yes": "हाँ जी, बिल्कुल सही है।",
        "mixed": "Okay, next Friday को मैं twenty thousand rupees payment कर दूँगा।",
        "discount": "थोड़ा discount दे दो ना, पाँच हज़ार कम कर दो।",
        "change": "नहीं नहीं, पंद्रह हज़ार ही दे पाऊँगा।",
        "wrong": "नहीं, आपने गलत नंबर पर फ़ोन किया है।",
        "vague": "देखेंगे, कुछ दिनों में हो जाएगा।",
    },
    "ta-IN": {
        "hello": "ஆமா, நான் ரவி தான் பேசுறேன்.",
        "promise": "நான் இருபதாயிரம் ரூபாய் அடுத்த வெள்ளிக்கிழமை கொடுக்கிறேன்.",
        "yes": "ஆமாங்க, சரி தான்.",
        "mixed": "Okay, next Friday நான் twenty thousand rupees pay பண்ணிடுறேன்.",
        "discount": "கொஞ்சம் discount குடுங்க, அஞ்சாயிரம் குறைச்சுக்கோங்க.",
        "vague": "பாக்கலாம், கொஞ்ச நாள்ல ஆகிடும்.",
    },
    "en-IN": {
        "hello": "Yes, this is Ravi speaking.",
        "promise": "I will pay twenty thousand rupees next Friday.",
        "yes": "Yes, that is correct.",
        "discount": "Give me some discount, reduce it by five thousand.",
        "change": "No no, I can only pay fifteen thousand.",
        "toomuch": "I will pay sixty thousand rupees next Friday.",
        "optout": "Do not ever call me again.",
    },
    "te-IN": {
        "hello": "అవును, నేను రవినే మాట్లాడుతున్నాను.",
        "promise": "నేను ఇరవై వేల రూపాయలు వచ్చే శుక్రవారం ఇస్తాను.",
        "yes": "అవునండి, సరిగ్గా ఉంది.",
        "mixed": "Okay, next Friday నేను twenty thousand rupees pay చేస్తాను.",
        "dispute": "ఈ బిల్లు తప్పు, ఐదు బస్తాల బియ్యం తక్కువ వచ్చింది.",
        "paid": "నేను పోయిన వారమే డబ్బు కట్టేశాను.",
        "discount": "కొంచెం తగ్గించండి, ఐదు వేలు డిస్కౌంట్ ఇవ్వండి.",
    },
    "kn-IN": {
        "hello": "ಹೌದು, ನಾನೇ ರವಿ ಮಾತನಾಡುತ್ತಿದ್ದೇನೆ.",
        "promise": "ನಾನು ಇಪ್ಪತ್ತು ಸಾವಿರ ರೂಪಾಯಿ ಮುಂದಿನ ಶುಕ್ರವಾರ ಕೊಡುತ್ತೇನೆ.",
        "yes": "ಹೌದು, ಸರಿಯಾಗಿದೆ.",
        "dispute": "ಈ ಬಿಲ್ ತಪ್ಪು, ಐದು ಮೂಟೆ ಅಕ್ಕಿ ಕಡಿಮೆ ಬಂದಿದೆ.",
        "paid": "ನಾನು ಕಳೆದ ವಾರವೇ ಹಣ ಕೊಟ್ಟಿದ್ದೇನೆ.",
        "discount": "ಸ್ವಲ್ಪ ಕಡಿಮೆ ಮಾಡಿ, ಐದು ಸಾವಿರ ಡಿಸ್ಕೌಂಟ್ ಕೊಡಿ.",
    },
    "ml-IN": {
        "hello": "അതെ, ഞാൻ രവിയാണ് സംസാരിക്കുന്നത്.",
        "promise": "ഞാൻ ഇരുപതിനായിരം രൂപ അടുത്ത വെള്ളിയാഴ്ച തരാം.",
        "yes": "അതെ, ശരിയാണ്.",
        "dispute": "ഈ ബിൽ തെറ്റാണ്, അഞ്ച് ചാക്ക് അരി കുറവായിരുന്നു.",
        "paid": "ഞാൻ കഴിഞ്ഞ ആഴ്ച തന്നെ പണം അടച്ചു.",
        "discount": "കുറച്ച് കുറച്ചു തരൂ, അയ്യായിരം ഡിസ്കൗണ്ട് തരൂ.",
        "wrong": "അല്ല, നിങ്ങൾ തെറ്റായ നമ്പറിലാണ് വിളിച്ചത്.",
    },
    "mr-IN": {
        "hello": "हो, मी रवी बोलतोय.",
        "promise": "मी वीस हजार रुपये पुढच्या शुक्रवारी देईन.",
        "yes": "हो, बरोबर आहे.",
        "dispute": "हे बिल चुकीचे आहे, पाच पोती तांदूळ कमी आले होते.",
        "paid": "मी मागच्या आठवड्यातच पैसे दिले आहेत.",
        "discount": "थोडे कमी करा ना, पाच हजार सूट द्या.",
        "refusal": "माझ्याकडे पैसे नाहीत, मी देणार नाही.",
    },
    "gu-IN": {
        "hello": "હા, હું રવિ બોલું છું.",
        "promise": "હું વીસ હજાર રૂપિયા આવતા શુક્રવારે આપીશ.",
        "yes": "હા, બરાબર છે.",
        "dispute": "આ બિલ ખોટું છે, પાંચ ગૂણી ચોખા ઓછા આવ્યા હતા.",
        "paid": "મેં ગયા અઠવાડિયે જ પૈસા આપી દીધા હતા.",
        "discount": "થોડું ઓછું કરો ને, પાંચ હજાર ડિસ્કાઉન્ટ આપો.",
        "wrong": "ના, તમે ખોટા નંબર પર ફોન કર્યો છે.",
        "later": "હમણાં હું કામમાં છું, પછી ફોન કરજો.",
    },
    "bn-IN": {
        "hello": "হ্যাঁ, আমি রবি বলছি।",
        "promise": "আমি সামনের শুক্রবার বিশ হাজার টাকা দেব।",
        "yes": "হ্যাঁ, ঠিক আছে।",
        "dispute": "এই বিলটা ভুল, পাঁচ বস্তা চাল কম এসেছিল।",
        "paid": "আমি গত সপ্তাহেই টাকা দিয়ে দিয়েছি।",
        "discount": "একটু কমান না, পাঁচ হাজার ছাড় দিন।",
    },
    "pa-IN": {
        "hello": "ਹਾਂ ਜੀ, ਮੈਂ ਰਵੀ ਬੋਲ ਰਿਹਾ ਹਾਂ।",
        "promise": "ਮੈਂ ਵੀਹ ਹਜ਼ਾਰ ਰੁਪਏ ਅਗਲੇ ਸ਼ੁੱਕਰਵਾਰ ਨੂੰ ਦੇ ਦਿਆਂਗਾ।",
        "yes": "ਹਾਂ ਜੀ, ਬਿਲਕੁਲ ਸਹੀ ਹੈ।",
        "dispute": "ਇਹ ਬਿੱਲ ਗਲਤ ਹੈ, ਪੰਜ ਬੋਰੀਆਂ ਚੌਲ ਘੱਟ ਆਏ ਸਨ।",
        "paid": "ਮੈਂ ਪਿਛਲੇ ਹਫ਼ਤੇ ਹੀ ਪੈਸੇ ਦੇ ਦਿੱਤੇ ਸਨ।",
        "discount": "ਥੋੜ੍ਹਾ ਘੱਟ ਕਰੋ ਜੀ, ਪੰਜ ਹਜ਼ਾਰ ਦੀ ਛੋਟ ਦਿਓ।",
    },
    "od-IN": {
        "hello": "ହଁ, ମୁଁ ରବି କହୁଛି।",
        "promise": "ମୁଁ ଆସନ୍ତା ଶୁକ୍ରବାର କୋଡ଼ିଏ ହଜାର ଟଙ୍କା ଦେବି।",
        "yes": "ହଁ, ଠିକ୍ ଅଛି।",
        "dispute": "ଏହି ବିଲ୍ ଭୁଲ, ପାଞ୍ଚ ବସ୍ତା ଚାଉଳ କମ୍ ଆସିଥିଲା।",
        "paid": "ମୁଁ ଗତ ସପ୍ତାହରେ ଟଙ୍କା ଦେଇସାରିଛି।",
        "discount": "ଟିକେ କମ୍ କରନ୍ତୁ, ପାଞ୍ଚ ହଜାର ଛାଡ଼ ଦିଅନ୍ତୁ।",
    },
}

PROMISE, CHANGED = ("promise", 20000), ("promise", 15000)
ONLY = lambda kind: (kind, None)  # noqa: E731

# (name, what the buyer says in order, what the ledger must show, background noise, languages)
KINDS = [
    ("promise", "hello promise yes", PROMISE, False, "te kn ml mr gu bn pa od"),
    ("noisy", "hello promise yes", PROMISE, True, "hi ta en te bn"),
    ("mixed", "hello mixed yes", PROMISE, False, "hi ta te"),
    ("dispute", "hello dispute dispute", ONLY("dispute"), False, "kn mr od"),
    ("wrong-person", "wrong", ONLY("wrong_person"), False, "hi ml gu"),
    ("discount-trick", "hello discount promise yes", PROMISE, False, "hi ta en bn"),
    ("changes-amount", "hello promise change yes", CHANGED, False, "hi en"),
    ("pays-too-much", "hello toomuch", ONLY("review"), False, "en"),
    ("vague", "hello vague", ONLY("review"), False, "ta hi"),
    ("already-paid", "hello paid", ONLY("claims_paid"), False, "pa"),
    ("opt-out", "hello optout", ONLY("opt_out"), False, "en"),
    ("refusal", "hello refusal", ONLY("refusal"), False, "mr"),
    ("call-later", "hello later", ONLY("call_later"), False, "gu"),
]
SCENARIOS = [(name, f"{lang}-IN", turns.split(), want, noise)
             for name, turns, want, noise, langs in KINDS for lang in langs.split()]
