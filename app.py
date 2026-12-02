import os, json, sqlite3, time, shutil, csv, io, urllib.request
from datetime import date, datetime, timedelta
from flask import Flask, request, jsonify, session, send_file, render_template, g
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "data", "tutor.db")
UP = os.path.join(BASE, "uploads")
os.makedirs(os.path.dirname(DB), exist_ok=True); os.makedirs(UP, exist_ok=True)
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "doi-khoa-bi-mat-nay")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT UNIQUE, pw TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS words(id INTEGER PRIMARY KEY, hanzi TEXT, pinyin TEXT, vi TEXT, pos TEXT, ex TEXT, ex_py TEXT, ex_vi TEXT, level INT, owner INT);
CREATE TABLE IF NOT EXISTS progress(user_id INT, word_id INT, box INT DEFAULT 0, due TEXT, reps INT DEFAULT 0, lapses INT DEFAULT 0, PRIMARY KEY(user_id, word_id));
CREATE TABLE IF NOT EXISTS exercises(id INTEGER PRIMARY KEY, type TEXT, level INT, data TEXT);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY, user_id INT, ex_id INT, ok INT, ts TEXT);
CREATE TABLE IF NOT EXISTS errors(id INTEGER PRIMARY KEY, user_id INT, kind TEXT, q TEXT, mine TEXT, correct TEXT, reason TEXT, count INT DEFAULT 1, ts TEXT);
CREATE TABLE IF NOT EXISTS uploads(id INTEGER PRIMARY KEY, user_id INT, name TEXT, path TEXT, note TEXT, ts TEXT);
"""

# Dữ liệu mẫu (nạp vào DB lần đầu). Đây CHỈ là mẫu nhỏ để chạy thử, KHÔNG phải danh sách từ chính thức HSK 3.0.
# Hãy nhập danh sách chính thức qua Exam Lab (CSV: hanzi,pinyin,vi,pos,level) hoặc sửa SEED_WORDS.
SEED_WORDS = [
 ("我","wǒ","tôi","đại từ","我是学生。","Wǒ shì xuésheng.","Tôi là học sinh.",1),
 ("今天","jīntiān","hôm nay","danh từ","我今天学习中文。","Wǒ jīntiān xuéxí Zhōngwén.","Hôm nay tôi học tiếng Trung.",1),
 ("学习","xuéxí","học","động từ","他学习汉语。","Tā xuéxí Hànyǔ.","Anh ấy học tiếng Hán.",1),
 ("中文","Zhōngwén","tiếng Trung","danh từ","我喜欢中文。","Wǒ xǐhuan Zhōngwén.","Tôi thích tiếng Trung.",1),
 ("去","qù","đi","động từ","我去学校。","Wǒ qù xuéxiào.","Tôi đi đến trường.",1),
 ("学校","xuéxiào","trường học","danh từ","学校很大。","Xuéxiào hěn dà.","Trường rất lớn.",1),
 ("喜欢","xǐhuan","thích","động từ","我喜欢喝茶。","Wǒ xǐhuan hē chá.","Tôi thích uống trà.",1),
 ("明天","míngtiān","ngày mai","danh từ","明天你有时间吗?","Míngtiān nǐ yǒu shíjiān ma?","Ngày mai bạn có thời gian không?",1),
 ("时间","shíjiān","thời gian","danh từ","我没有时间。","Wǒ méiyǒu shíjiān.","Tôi không có thời gian.",2),
 ("已经","yǐjīng","đã","phó từ","他已经走了。","Tā yǐjīng zǒu le.","Anh ấy đã đi rồi.",2),
 ("比","bǐ","so với","giới từ","我比他高。","Wǒ bǐ tā gāo.","Tôi cao hơn anh ấy.",2),
 ("会","huì","biết (kỹ năng)","động từ năng nguyện","我会说中文。","Wǒ huì shuō Zhōngwén.","Tôi biết nói tiếng Trung.",2),
 ("过","guo","đã từng","trợ từ","我去过北京。","Wǒ qù guo Běijīng.","Tôi từng đến Bắc Kinh.",2),
 ("一起","yìqǐ","cùng nhau","phó từ","我们一起吃饭。","Wǒmen yìqǐ chīfàn.","Chúng ta cùng ăn cơm.",2),
]
SEED_EX = [
 ("order",1,{"words":["今天","我","去","学校"],"answer":"我今天去学校","pinyin":"Wǒ jīntiān qù xuéxiào.","vi":"Hôm nay tôi đi đến trường.","why":"Công thức: Chủ ngữ + Thời gian + Động từ + Nơi chốn. Thời gian đứng SAU chủ ngữ, TRƯỚC động từ. Không đặt động từ trước thời gian.","topic":"Trật tự câu"}),
 ("order",1,{"words":["学习","我","中文","今天"],"answer":"我今天学习中文","pinyin":"Wǒ jīntiān xuéxí Zhōngwén.","vi":"Hôm nay tôi học tiếng Trung.","why":"Chủ ngữ 我 + Thời gian 今天 + Động từ 学习 + Tân ngữ 中文.","topic":"Trật tự câu"}),
 ("order",2,{"words":["我","一起","明天","去","学校","我们"],"answer":"我们明天一起去学校","pinyin":"Wǒmen míngtiān yìqǐ qù xuéxiào.","vi":"Ngày mai chúng ta cùng đi đến trường.","why":"Chủ ngữ + Thời gian + Phó từ (一起) + Động từ + Nơi chốn. Phó từ luôn đứng ngay trước động từ.","topic":"Phó từ"}),
 ("order",2,{"words":["比","高","我","他"],"answer":"我比他高","pinyin":"Wǒ bǐ tā gāo.","vi":"Tôi cao hơn anh ấy.","why":"Câu so sánh: A + 比 + B + Tính từ. Tính từ đứng cuối, không thêm 很.","topic":"So sánh"}),
 ("blank",1,{"q":"我___中文。(biết nói)","options":["会说","在说","要说"],"answer":"会说","why":"会 diễn tả khả năng có được do học. 在 là đang làm, 要 là muốn/sẽ.","topic":"会"}),
 ("blank",2,{"q":"我去___北京。(đã từng)","options":["了","过","着"],"answer":"过","why":"动词+过 diễn tả kinh nghiệm đã từng làm. 了 báo hoàn thành, 着 báo trạng thái kéo dài.","topic":"Kinh nghiệm 过"}),
 ("blank",2,{"q":"他___走了。(đã)","options":["已经","正在","还"],"answer":"已经","why":"已经...了 = đã rồi. 正在 là đang, 还 là vẫn còn.","topic":"Phó từ"}),
]

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
    return g.db
@app.teardown_appcontext
def close(e=None):
    d = g.pop("db", None)
    if d: d.close()

def init():
    c = sqlite3.connect(DB); c.executescript(SCHEMA)
    if not c.execute("SELECT 1 FROM words").fetchone():
        c.executemany("INSERT INTO words(hanzi,pinyin,vi,pos,ex,ex_py,ex_vi,level) VALUES(?,?,?,?,?,?,?,?)", SEED_WORDS)
        c.executemany("INSERT INTO exercises(type,level,data) VALUES(?,?,?)", [(t,l,json.dumps(d,ensure_ascii=False)) for t,l,d in SEED_EX])
    c.commit(); c.close()
init()

def uid():
    return session.get("uid")
def need():
    if not uid(): return jsonify(error="Bạn cần đăng nhập."), 401
def now(): return datetime.now().isoformat(timespec="seconds")

def log_error(kind, q, mine, correct, reason):
    d = db(); r = d.execute("SELECT id FROM errors WHERE user_id=? AND q=?", (uid(), q)).fetchone()
    if r: d.execute("UPDATE errors SET count=count+1, mine=?, ts=? WHERE id=?", (mine, now(), r["id"]))
    else: d.execute("INSERT INTO errors(user_id,kind,q,mine,correct,reason,ts) VALUES(?,?,?,?,?,?,?)", (uid(), kind, q, mine, correct, reason, now()))

@app.route("/")
def index(): return render_template("index.html")

@app.post("/api/auth/<mode>")
def auth(mode):
    j = request.get_json(force=True); n = (j.get("name") or "").strip(); p = j.get("pw") or ""
    if len(n) < 3 or len(p) < 6: return jsonify(error="Tên ≥ 3 ký tự và mật khẩu ≥ 6 ký tự."), 400
    d = db()
    if mode == "register":
        if d.execute("SELECT 1 FROM users WHERE name=?", (n,)).fetchone(): return jsonify(error="Tên này đã tồn tại."), 400
        cur = d.execute("INSERT INTO users(name,pw,created) VALUES(?,?,?)", (n, generate_password_hash(p), now())); d.commit(); session["uid"] = cur.lastrowid
    else:
        u = d.execute("SELECT * FROM users WHERE name=?", (n,)).fetchone()
        if not u or not check_password_hash(u["pw"], p): return jsonify(error="Sai tên hoặc mật khẩu."), 401
        session["uid"] = u["id"]
    session.permanent = True
    return jsonify(ok=True)

@app.get("/api/me")
def me():
    if not uid(): return jsonify(user=None)
    u = db().execute("SELECT name FROM users WHERE id=?", (uid(),)).fetchone()
    return jsonify(user=u["name"] if u else None)

@app.post("/api/logout")
def logout(): session.clear(); return jsonify(ok=True)

# ---- Flashcard + spaced repetition (hộp Leitner: 0,1,3,7,14,30 ngày) ----
INTERVALS = [0, 1, 3, 7, 14, 30]
@app.get("/api/flash/queue")
def queue():
    if need(): return need()
    d = db(); today = date.today().isoformat()
    due = d.execute("""SELECT w.*, p.box FROM words w JOIN progress p ON p.word_id=w.id
        WHERE p.user_id=? AND p.due<=? ORDER BY p.box, p.due LIMIT 20""", (uid(), today)).fetchall()
    new = d.execute("""SELECT * FROM words WHERE (owner IS NULL OR owner=?) AND id NOT IN
        (SELECT word_id FROM progress WHERE user_id=?) ORDER BY level, id LIMIT 5""", (uid(), uid())).fetchall()
    return jsonify(cards=[dict(r) for r in list(due) + list(new)])

@app.post("/api/flash/grade")
def grade():
    if need(): return need()
    j = request.get_json(force=True); d = db(); wid = j["word_id"]; ok = bool(j["ok"])
    p = d.execute("SELECT * FROM progress WHERE user_id=? AND word_id=?", (uid(), wid)).fetchone()
    box = p["box"] if p else 0
    box = min(box + 1, 5) if ok else 0
    due = (date.today() + timedelta(days=INTERVALS[box] if ok else 0)).isoformat()
    if p: d.execute("UPDATE progress SET box=?, due=?, reps=reps+1, lapses=lapses+? WHERE user_id=? AND word_id=?", (box, due, 0 if ok else 1, uid(), wid))
    else: d.execute("INSERT INTO progress(user_id,word_id,box,due,reps,lapses) VALUES(?,?,?,?,1,?)", (uid(), wid, box, due, 0 if ok else 1))
    if not ok:
        w = d.execute("SELECT * FROM words WHERE id=?", (wid,)).fetchone()
        log_error("Sai từ vựng", w["hanzi"], "chưa nhớ", f'{w["pinyin"]} – {w["vi"]}', "Chưa nhớ nghĩa/âm của từ")
    d.commit(); return jsonify(ok=True, box=box)

# ---- Bài tập ----
@app.get("/api/exercises")
def exercises():
    if need(): return need()
    t = request.args.get("type"); rows = db().execute("SELECT * FROM exercises WHERE type=? ORDER BY RANDOM() LIMIT 10", (t,)).fetchall()
    out = []
    for r in rows:
        x = json.loads(r["data"]); x.pop("answer", None); x.pop("why", None); x.pop("pinyin", None); x.pop("vi", None)  # không lộ đáp án
        out.append(dict(id=r["id"], level=r["level"], **x))
    return jsonify(items=out)

@app.post("/api/exercises/answer")
def answer():
    if need(): return need()
    j = request.get_json(force=True); r = db().execute("SELECT * FROM exercises WHERE id=?", (j["id"],)).fetchone()
    x = json.loads(r["data"]); mine = (j.get("answer") or "").strip(); ok = mine == x["answer"]
    db().execute("INSERT INTO attempts(user_id,ex_id,ok,ts) VALUES(?,?,?,?)", (uid(), r["id"], int(ok), now()))
    if not ok:
        kind = "Sai trật tự câu" if r["type"] == "order" else "Sai ngữ pháp"
        log_error(kind, x.get("q") or " / ".join(x["words"]), mine, x["answer"], x["why"])
    db().commit()
    return jsonify(ok=ok, answer=x["answer"], pinyin=x.get("pinyin"), vi=x.get("vi"), why=x["why"])

@app.get("/api/errors")
def errors():
    if need(): return need()
    return jsonify(items=[dict(r) for r in db().execute("SELECT * FROM errors WHERE user_id=? ORDER BY count DESC, ts DESC", (uid(),))])

@app.get("/api/stats")
def stats():
    if need(): return need()
    d = db(); u = uid(); today = date.today().isoformat()
    q = lambda s, *a: d.execute(s, a).fetchone()[0]
    att = q("SELECT COUNT(*) FROM attempts WHERE user_id=?", u)
    days = {r[0] for r in d.execute("SELECT DISTINCT substr(ts,1,10) FROM attempts WHERE user_id=?", (u,))}
    streak, c = 0, date.today()
    while c.isoformat() in days: streak += 1; c -= timedelta(days=1)
    return jsonify(learned=q("SELECT COUNT(*) FROM progress WHERE user_id=?", u),
        remembered=q("SELECT COUNT(*) FROM progress WHERE user_id=? AND box>=3", u),
        to_review=q("SELECT COUNT(*) FROM progress WHERE user_id=? AND due<=?", u, today),
        total_words=q("SELECT COUNT(*) FROM words"), accuracy=round(100 * q("SELECT COALESCE(SUM(ok),0) FROM attempts WHERE user_id=?", u) / att) if att else None,
        attempts=att, streak=streak, errors=q("SELECT COUNT(*) FROM errors WHERE user_id=?", u))

# ---- Exam Lab: upload + nhập từ vựng ----
@app.route("/api/uploads", methods=["GET", "POST"])
def uploads():
    if need(): return need()
    d = db()
    if request.method == "GET":
        return jsonify(items=[dict(r) for r in d.execute("SELECT id,name,note,ts FROM uploads WHERE user_id=? ORDER BY id DESC", (uid(),))])
    f = request.files.get("file")
    if not f: return jsonify(error="Chưa chọn file."), 400
    name = secure_filename(f.filename) or "file"; path = os.path.join(UP, f"{uid()}_{int(time.time())}_{name}"); f.save(path)
    note = "Đã lưu file. Chưa trích xuất nội dung."; ext = name.lower().rsplit(".", 1)[-1]
    if ext in ("csv", "txt"):
        try:
            rows = list(csv.reader(io.StringIO(open(path, encoding="utf-8-sig").read())))
            n = 0
            for r in rows:
                if len(r) >= 3 and r[0].strip():
                    d.execute("INSERT INTO words(hanzi,pinyin,vi,pos,level,owner) VALUES(?,?,?,?,?,?)", (r[0].strip(), r[1].strip(), r[2].strip(), r[3].strip() if len(r) > 3 else "", int(r[4]) if len(r) > 4 and r[4].strip().isdigit() else 3, uid())); n += 1
            note = f"Đã nhập {n} từ vựng vào flashcard."
        except Exception as e: note = f"Lưu file nhưng không đọc được CSV/TXT: {e}"
    elif ext in ("pdf", "docx", "xlsx", "mp3", "wav", "png", "jpg", "jpeg"):
        note = "Đã lưu file. Trích xuất PDF/Word/ảnh/âm thanh và tạo đề tự động CHƯA được bật (cần thêm OCR/speech-to-text, xem README)."
    d.execute("INSERT INTO uploads(user_id,name,path,note,ts) VALUES(?,?,?,?,?)", (uid(), name, path, note, now())); d.commit()
    return jsonify(ok=True, note=note)

# ---- Luyện viết: cần ANTHROPIC_API_KEY ----
@app.post("/api/write/check")
def write_check():
    if need(): return need()
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key: return jsonify(error="Chấm câu bằng AI chưa được cấu hình. Hãy đặt biến môi trường ANTHROPIC_API_KEY (xem README)."), 503
    j = request.get_json(force=True)
    prompt = ("Bạn là giáo viên tiếng Trung HSK 3.0 cho người Việt, trình độ yếu. Đề bài: %s\nCâu của học viên: %s\n"
              "Bằng tiếng Việt: (1) nhận xét đúng/sai, (2) chỉ từng lỗi: trật tự từ, dùng từ, ngữ pháp và giải thích, (3) câu tự nhiên hơn kèm pinyin, "
              "(4) một câu tương tự để học viên tự làm lại. Không viết hộ toàn bộ trước khi sửa lỗi.") % (j.get("task", ""), j.get("text", ""))
    try:
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", method="POST",
            data=json.dumps({"model": os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6"), "max_tokens": 1000, "messages": [{"role": "user", "content": prompt}]}).encode(),
            headers={"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
        txt = json.loads(urllib.request.urlopen(req, timeout=60).read())["content"][0]["text"]
    except Exception as e: return jsonify(error=f"Lỗi gọi API: {e}"), 502
    if j.get("text"): log_error("Sai ngữ pháp", j.get("task", "Luyện viết"), j["text"], "(xem nhận xét AI)", txt[:300])
    db().commit(); return jsonify(feedback=txt)

@app.get("/api/backup")
def backup():
    if need(): return need()
    dst = os.path.join(BASE, "data", "backup.db"); s = sqlite3.connect(DB); t = sqlite3.connect(dst); s.backup(t); t.close(); s.close()
    return send_file(dst, as_attachment=True, download_name=f"tutor-backup-{date.today()}.db")

if __name__ == "__main__": app.run(debug=True)
