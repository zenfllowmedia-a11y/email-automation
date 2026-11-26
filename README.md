# 📧 Bulk Email Automation (Gmail + Google Sheets/Docs)

Google Sheet / Google Doc / CSV से ईमेल पढ़कर हर व्यक्ति को **अलग-अलग** ईमेल भेजता है।
इसमें AI की ज़रूरत नहीं है — सीधी स्क्रिप्ट है, इसलिए तेज़ और भरोसेमंद है।

## Step 1: Google API सेटअप (एक बार)
1. https://console.cloud.google.com पर नया Project बनाओ।
2. **APIs & Services → Library** में ये तीन API Enable करो: **Gmail API**, **Google Sheets API**, **Google Docs API**।
3. **OAuth consent screen** → External चुनो → **Test users** में अपना Gmail जोड़ो।
4. **Credentials → Create Credentials → OAuth client ID → Desktop app**।
5. JSON डाउनलोड करो, नाम बदलकर `credentials.json` करो और इस फ़ोल्डर में रखो।

## Step 2: PC पर इंस्टॉल
Python 3.9+ चाहिए।
```bash
git clone <आपका-repo-link>
cd email-automation
python -m venv .venv
.venv\Scripts\activate        # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Step 3: ईमेल लिस्ट तैयार करो
- **Google Sheet**: पहली row में `email` और `name` लिखो, नीचे लोगों की list। Sheet का लिंक `config.yaml` में डालो (`type: sheet`)।
- **Google Doc**: बस ईमेल लिख दो (हर लाइन में एक), `type: doc`।
- **CSV**: `recipients.csv` भरो, `type: csv`।

(अपने Google अकाउंट से बनी Sheet/Doc सीधे पढ़ी जाती है, पब्लिक करने की ज़रूरत नहीं।)

## Step 4: मैसेज लिखो
`message.txt` खोलो। पहली लाइन `Subject: ...`, फिर खाली लाइन, फिर मैसेज। `{name}` की जगह हर व्यक्ति का नाम आएगा।

## Step 5: चलाओ
```bash
python send_emails.py --dry-run   # पहले टेस्ट: कुछ भेजता नहीं, सिर्फ दिखाता है
python send_emails.py             # असली भेजना (yes पूछेगा)
```
पहली बार ब्राउज़र खुलेगा, Gmail से Allow करो। उसके बाद `token.json` बन जाएगा।

## ज़रूरी बातें
- `sent_log.csv` में हर भेजा गया ईमेल दर्ज होता है; दोबारा चलाने पर उन्हें दोबारा नहीं भेजा जाता।
- Gmail की सीमा: फ्री अकाउंट पर लगभग **500 ईमेल/दिन**, Workspace पर ज़्यादा। 100 लोगों के लिए ठीक है।
- सिर्फ उन्हीं को भेजो जिन्होंने अनुमति दी हो, वरना ईमेल spam में जा सकते हैं।
- `credentials.json` और `token.json` कभी GitHub पर अपलोड मत करना (`.gitignore` में पहले से हैं)।
