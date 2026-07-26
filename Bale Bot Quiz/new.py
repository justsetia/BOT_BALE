import requests
import time
import json
import threading
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from threading import Lock
#hangman
TOKEN = ""

BASE_URL = f"https://tapi.bale.ai/bot{TOKEN}/"

lock = Lock()
user_lang = {}
question_file = {}
session = requests.Session()

user_states = {}
user_scores = {}
chat_ids = set()

all_questions = []
day = 1
offset = 0


def load_chat_ids():
    global chat_ids
    try:
        with open("chatID.txt", "r", encoding="utf-8") as f:
            chat_ids = {line.strip() for line in f}
    except FileNotFoundError:
        chat_ids = set()


def save_chat_id(chat_id):
    chat_ids.add(str(chat_id))
    with open("chatID.txt", "a", encoding="utf-8") as f:
        f.write(str(chat_id) + "\n")


def load_questions(filename="questionDay.txt"):
    questions = []
    try:
        with open(filename, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split("|")
                if len(parts) == 3:
                    q, opts, correct = parts
                    questions.append({
                        "question": q,
                        "options": opts.split(","),
                        "correct": correct.strip()
                    })
    except FileNotFoundError:
        print("questionDay.txt not found")
    return questions


def move_questions(filename, time):
    global day, all_questions

    if time:
        day += 1
    questions = []

    if day % 7 == 0:
        end = (day // 7) * 60
        start = end - 59
    else:
        end = day * 10 - (day // 7) * 10
        start = end - 9
    print(day)
    print(start, end)
    with open(filename, "r", encoding="utf-8") as f:
        current = 1
        for line in f:
            if current < start:
                current += 1
                continue
            if current > end:
                break

            parts = line.strip().split("|")
            if len(parts) == 3:
                q, opts, correct = parts
                questions.append({
                    "question": q,
                    "options": opts.split(","),
                    "correct": correct.strip()
                })
            current += 1

    with open("questionDay.txt", "w", encoding="utf-8") as fw:
        for q in questions:
            fw.write(q["question"] + "|" +
                     ",".join(q["options"]) + "|" +
                     q["correct"] + "\n")

    all_questions = load_questions()

    print(f"Generated questions for day {day}: {start} → {end}")


def send_message(chat_id, text):
    try:
        session.post(BASE_URL + "sendMessage",
                     data={"chat_id": chat_id, "text": text},
                     timeout=2)
    except:
        pass


def send_question(chat_id, q_index):
    with lock:
        total_questions = len(all_questions)

    # No more questions => show final result
    if q_index >= total_questions:

        score = user_scores.get(chat_id, 0)

        if score > 7:
            msg = f"آزمون تمام شد! عالی بودی 🎉\n\nتعداد درست: {score} از 10"
        elif score > 4:
            msg = f"آزمون تمام شد! خوب بود 🙂\n\nتعداد درست: {score} از 10"
        elif score > 2:
            msg = f"آزمون تمام شد! گند زدی 🤨\n\nتعداد درست: {score} از 10"
        else:
            msg = f"آزمون تمام شد! اصلا درس میخونی؟! 😑\n\nتعداد درست: {score} از 10"

        send_message(chat_id, msg)
        save_chat_id(chat_id)
        send_message(chat_id, "برو درس بخون 😉\nفردا دوباره می‌بینمت")

        user_states.pop(chat_id, None)
        user_scores.pop(chat_id, None)
        return

    # Load current question
    q_obj = all_questions[q_index]
    options = q_obj["options"]  # always 4 items

    labels = ["D", "C", "B", "A"]
    label_fix = ["A", "B", "C", "D"]
    order = [3, 2, 1, 0]

    # Build text (long)
    labeled_text = ""
    for i in range(4):
        opt_index = order[i]
        labeled_text += f"{label_fix[i]}) {options[opt_index]}\n"

    # Build one-row keyboard A B C D left->right
    keyboard = {
        "inline_keyboard": [[
            {
                "text": labels[i],
                "callback_data": f"{q_index}:{i}"
            }
            for i in range(4)
        ]]
    }

    try:
        session.post(
            BASE_URL + "sendMessage",
            data={
                "chat_id": chat_id,
                "text": f"سوال {q_index + 1}:\n{q_obj['question']}\n\n{labeled_text}",
                "reply_markup": json.dumps(keyboard, ensure_ascii=False)
            },
            timeout=2
        )
    except Exception as e:
        print("Error in send_question:", e)


def handle_callback(callback_query):
    chat_id = callback_query["message"]["chat"]["id"]
    data = callback_query["data"]

    chat_id = callback_query["message"]["chat"]["id"]
    data = callback_query["data"]

    if data == "lang_en":
        question_file[chat_id] = "questions.txt"
        user_lang[chat_id] = "en"

        user_scores[chat_id] = 0
        user_states[chat_id] = 0

        move_questions(question_file[chat_id], False)

        send_message(chat_id, "Let's start the quiz 🚀")
        send_question(chat_id, 0)
        return

    if data == "lang_fa":

        question_file[chat_id] = "persian_questions.txt"
        user_lang[chat_id] = "fa"

        user_scores[chat_id] = 0
        user_states[chat_id] = 0

        move_questions(question_file[chat_id], False)

        send_message(chat_id, "بزن بریم برای آزمون 🚀")
        send_question(chat_id, 0)

        return
    else:
        q_index_str, ans_index_str = data.split(":")
        q_index = int(q_index_str)
        ans_index = int(ans_index_str)

        question = all_questions[q_index]
        options = question["options"]

        correct_text = question["correct"]

        user_answer = options[ans_index]

        if user_answer == correct_text:
            user_scores[chat_id] = user_scores.get(chat_id, 0) + 1
            response_text = "✅ ماشالا! درست بود."
        else:
            response_text = f"❌ اشتباه بود.\nجواب درست: {correct_text}"

        send_message(chat_id, response_text)

        user_states[chat_id] = q_index + 1
        send_question(chat_id, user_states[chat_id])


def botloop():
    global offset

    while True:

        try:

            response = session.get(
                BASE_URL + "getUpdates",
                params={"offset": offset, "timeout": 60},
                timeout=65
            )

            updates = response.json()

            results = updates.get("result", [])

            if not results:
                time.sleep(0.2)

            for result in results:

                offset = result["update_id"] + 1

                if "message" in result:

                    msg = result["message"]

                    chat_id = msg["chat"]["id"]

                    text = msg.get("text", "")

                    if text == "/start":

                        if str(chat_id) in chat_ids:

                            send_message(chat_id, "آزمون امروز را شرکت کردی. فردا می بینمت ☺️")

                        else:
                            keyboard = {
                                "inline_keyboard": [[
                                    {"text": "English 🇬🇧", "callback_data": "lang_en"},
                                    {"text": "فارسی 🇮🇷", "callback_data": "lang_fa"}
                                ]]
                            }

                            session.post(
                                BASE_URL + "sendMessage",
                                data={
                                    "chat_id": chat_id,
                                    "text": "زبان آزمون را انتخاب کن:",
                                    "reply_markup": json.dumps(keyboard, ensure_ascii=False)
                                }
                            )

                        # user_scores[chat_id] = 0
                        # user_states[chat_id] = 0

                        # send_message(chat_id, "بزن بریم برای آزمون! 🚀")

                        # send_question(chat_id, 0)

                elif "callback_query" in result:

                    handle_callback(result["callback_query"])

        except requests.exceptions.Timeout:
            continue

        except Exception as e:

            print("Error:", e)

            time.sleep(2)


def clear_chatID():
    global chat_ids
    chat_ids = set()

    with open("chatID.txt", "w", encoding="utf-8"):
        pass
    return


def midnight_checker():
    # tehran = ZoneInfo("Asia/Tehran")

    last_day = None

    while True:

        now = datetime.now(timezone.utc)

        if now.hour == 0 and now.minute == 41:

            if last_day != now.day:
                print("New day detected")
                with lock:
                    clear_chatID()
                    move_questions("questions.txt", True)

                last_day = now.day

        time.sleep(30)


load_chat_ids()

bot_thread = threading.Thread(target=botloop)

clock_thread = threading.Thread(target=midnight_checker)

bot_thread.start()

clock_thread.start()

bot_thread.join()

clock_thread.join()
