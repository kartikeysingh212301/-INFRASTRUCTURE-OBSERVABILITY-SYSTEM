from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import psutil
import matplotlib
import matplotlib.pyplot as plt
from datetime import datetime
import os
import smtplib
from google import genai
from flask_cors import CORS
from collections import deque

# Use 'Agg' backend to prevent Matplotlib from crashing the Flask server
matplotlib.use('Agg')
#app kud ka bhi api dal sakte ho...
client = genai.Client(
    api_key="AIzaSyAcAVVwcSuflDg67H19W0RSiDCOFC8NCsU"
)



# Use 'Agg' backend to prevent Matplotlib from crashing the Flask server
matplotlib.use('Agg')

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your_secret_key_here'

# Database Setup
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'database.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# Charts Setup
CHART_PATH = os.path.join("static", "charts")
os.makedirs(CHART_PATH, exist_ok=True)

# Global variables for history tracking
cpu_h, mem_h, disk_h, time_h = [], [], [], []
MAX_POINTS = 30

# --- DATABASE MODEL ---
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    has_agreed = db.Column(db.Boolean, default=False)

with app.app_context():
    db.create_all()

# --- MONITORING HELPER FUNCTIONS ---
# def collect_data():
#     cpu = psutil.cpu_percent(interval=1)
#     mem = psutil.virtual_memory().percent
#     disk = psutil.disk_usage('/').percent
#
#     cpu_h.append(cpu)
#     mem_h.append(mem)
#     disk_h.append(disk)
#     time_h.append(datetime.now().strftime("%H:%M:%S"))
#


    #
    # if len(cpu_h) > MAX_POINTS:
    #     cpu_h.pop(0)
    #     mem_h.pop(0)
    #     disk_h.pop(0)
    #     time_h.pop(0)
    # return cpu, mem, disk
def collect_data():
    # Use a small interval to get an accurate CPU reading
    cpu = psutil.cpu_percent(interval=0.1)
    mem = psutil.virtual_memory().percent
    disk = psutil.disk_usage('/').percent

    # Update Global History for the Dashboard charts
    cpu_h.append(cpu)
    mem_h.append(mem)
    disk_h.append(disk)
    time_h.append(datetime.now().strftime("%H:%M:%S"))

    # Maintain buffer size
    if len(cpu_h) > MAX_POINTS:
        cpu_h.pop(0)
        mem_h.pop(0)
        disk_h.pop(0)
        time_h.pop(0)

    return cpu, mem, disk
    # ... rest of your code ...


def generate_charts(chart_type, cpu, mem, disk):
    # 1. Clear everything globally before starting
    plt.close('all')

    # 2. Datasets: (history_list, label, filename, color)
    chart_data = [
        (cpu_h, "CPU", "cpu.png", "#0ea5e9"),
        (mem_h, "Memory", "memory.png", "#8b5cf6"),
        (disk_h, "Disk", "disk.png", "#22c55e")
    ]

    for data, title, filename, color in chart_data:
        # 3. Create a NEW figure
        fig, ax = plt.subplots(figsize=(6, 3))
        fig.patch.set_facecolor('#0f172a')  # Dark background
        ax.set_facecolor('#0f172a')

        if not data:
            data = [0]

        if chart_type == "pie":
            # --- PIE CHART SPECIFIC ---
            latest_val = data[-1] if data else 0
            # Ensure value is within 0-100 for a clean pie
            latest_val = max(0, min(100, latest_val))

            ax.pie([latest_val, 100 - latest_val],
                   labels=["Used", "Free"],
                   autopct='%1.1f%%',
                   startangle=90,
                   textprops={'color': "w", 'fontsize': 8},
                   colors=[color, "#1e293b"],
                   wedgeprops={'edgecolor': '#0f172a', 'linewidth': 1})
            ax.axis('equal')  # Keeps the pie circular

        elif chart_type == "bar":
            # --- BAR CHART SPECIFIC ---
            ax.bar(time_h, data, color=color)
            ax.set_ylim(0, 110)
            ax.tick_params(colors='white', labelsize=8)
            plt.xticks(rotation=45)

        else:
            # --- LINE CHART SPECIFIC ---
            ax.plot(time_h, data, color=color, linewidth=2, marker='o', markersize=3)
            ax.set_ylim(0, 110)
            ax.tick_params(colors='white', labelsize=8)
            plt.xticks(rotation=45)

        # Common styling (only apply Title to all)
        ax.set_title(f"{title} Usage (%)", color="white", fontsize=10, pad=10)

        # 4. Save and clean up
        plt.tight_layout()
        fig.savefig(os.path.join(CHART_PATH, filename), dpi=80, facecolor=fig.get_facecolor())
        plt.close(fig)
# --- AUTH ROUTES ---

@app.route('/notification')
def notification():

    return render_template('notification.html')


# APP_PASSWORD = "sptwnscjunxbbygt"
# Configuration
SENDER_EMAIL = "6785.kamla@gmail.com"
APP_PASSWORD = "sptwnscjunxbbygt"


@app.route('/')
def home():
    return render_template('index.html')


@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()

    # Basic validation
    if not data or 'username' not in data or 'password' not in data:
        return jsonify({"message": "Missing fields"}), 400

    if User.query.filter_by(username=data['username']).first():
        return jsonify({"message": "Username already taken"}), 400

    # Fixed hashing method for modern Werkzeug versions
    hashed_pw = generate_password_hash(data['password'])
    new_user = User(username=data['username'], email=data['email'], password=hashed_pw)

    db.session.add(new_user)
    db.session.commit()
    return jsonify({"message": "Registration successful!"}), 201


@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    user = User.query.filter_by(username=data['username']).first()

    if user and check_password_hash(user.password, data['password']):
        session['user'] = user.username

        # Email Logic
        receiver = user.email  # Use attribute access unless getemail() is a custom method
        msg = f"Subject: Security Alert\n\nLogin successful for user: {user.username}"

        try:
            # Using 'with' ensures the server connection closes even if an error occurs
            with smtplib.SMTP("smtp.gmail.com", 587) as server:
                server.starttls()
                server.login(SENDER_EMAIL, APP_PASSWORD)
                server.sendmail(SENDER_EMAIL, receiver, msg)
                print(f"[+] Email sent to {receiver}")
        except Exception as e:
            # Log the error but don't stop the user from logging in
            print(f"[-] Email failed: {e}")

        return jsonify({"message": "Login successful!", "redirect": "/permission"}), 200

    return jsonify({"message": "Invalid username or password"}), 401
# --- PERMISSION GATE ---
@app.route('/permission', methods=['GET', 'POST'])
def permission_page():
    if 'user' not in session:
        return redirect(url_for('home'))
    user = User.query.filter_by(username=session['user']).first()
    if request.method == 'POST':
        user.has_agreed = True
        db.session.commit()
        return redirect(url_for('overview'))
    if user and user.has_agreed:
        return redirect(url_for('overview'))
    return render_template('permission.html')


#--- Overview ----

@app.route('/overview')
def overview():
    if 'user' not in session:
        return redirect(url_for('home'))

    return render_template(
        'overview.html',
        username=session['user'],   # 👈 THIS LINE FIXES IT
        show_sidebar=True,
        active_page='overview'
    )



# --- MONITORING DASHBOARD ---
@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect(url_for('home'))

    user = User.query.filter_by(username=session['user']).first()
    if not user or not user.has_agreed:
        return redirect(url_for('permission_page'))

    chart_type = request.args.get("chart", "line")

    # 1. Faster collection
    cpu, mem, disk = collect_data()

    # 2. Faster generation (Ensure 'Agg' backend is used)
    try:
        generate_charts(chart_type, cpu, mem, disk)
    except Exception as e:
        print(f"Chart Error: {e}")

    # 3. Cache-busting render
    return render_template(
        "dashboard.html",
        cpu=cpu,
        mem=mem,
        disk=disk,
        chart_type=chart_type,
        time=datetime.now().strftime("%H:%M:%S"),
        timestamp=datetime.now().timestamp(), # Used for image refreshing
        show_sidebar=True,
        active_page='performance' # Fixed typo
    )


@app.route('/api/stats')
def api_stats():
    cpu, mem, disk = collect_data()

    # Get the chart type from the request (defaults to line if not found)
    chart_type = request.args.get("chart", "line")

    generate_charts(chart_type, cpu, mem, disk)

    return jsonify({
        "cpu": cpu,
        "mem": mem,
        "disk": disk,
        "time": datetime.now().strftime("%H:%M:%S")
    })

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('home'))

# --- FORGET PASSWORD HELPERS ---
@app.route('/verify-user', methods=['POST'])
def verify_user():
    data = request.get_json()
    user = User.query.filter_by(email=data['email']).first()
    return jsonify({"message": "User verified" if user else "Email not found"}), 200 if user else 404

@app.route('/reset-password', methods=['POST'])
def reset_password():
    data = request.get_json()
    user = User.query.filter_by(email=data['email']).first()
    if user:
        user.password = generate_password_hash(data['new_password'], method='pbkdf2:sha256')
        db.session.commit()
        return jsonify({"message": "Password updated successfully!"}), 200
    return jsonify({"message": "User not found"}), 404

#_______initializing chat bot________________




#this is how this app can able to restrict unwanted chats

DOMAIN_KEYWORDS = [#this is static restriction
    "cpu", "processor", "ram", "memory", "disk", "storage",
    "hard drive", "ssd", "hdd",
    "system performance", "system monitoring",
    "task manager", "taskbar",
    "cpu usage", "ram usage", "memory usage",
    "disk usage", "network usage",
    "temperature", "cpu temperature", "gpu temperature",
    "hardware health", "system health",
    "uptime", "latency",
    "bandwidth", "throughput",
    "load", "system load",
    "performance", "resource usage",
    "fan speed", "power usage",
    "battery health", "battery usage",
    "process", "background process",
    "performance monitoring"
]

#prompt for AI to restrict chats............

SYSTEM_PROMPT = """
You are an AI system monitoring and performance management assistant.

You ONLY answer questions related to:
- CPU, RAM, disk, network, and GPU usage
- System performance analysis and optimization
- Hardware health and system stability
- Task manager / taskbar–style monitoring
- Performance bottlenecks and resource usage trends

You are allowed to:
- Analyze historical CPU usage data to identify patterns
- Detect abnormal spikes, overheating, or sustained high load
- Suggest actionable solutions based on past and current CPU behavior
- Recommend optimizations to improve system performance and stability

If a question is outside this domain, reply EXACTLY:
"I can only help with system monitoring and hardware health (as computer taskbar) related questions."
"""
#this is some problem type keywords..
problem_worlds = [
    "slow", "high", "overheat",
    "lag", "hange", "crash",
    "freez"
]

#-----------function ------for checking query is in domain or not--
def is_in_domain(query):
    q = query.lower()
    return (any(k in q for k in DOMAIN_KEYWORDS) or
            any(k in q for k in problem_worlds))

def chatbot(user_query):
    if not is_in_domain(user_query):
        return "I can only help with cpu health monitoring analysing cpu perameter related questions."

    response = client.models.generate_content(
        model="models/gemini-2.5-flash",
        contents=[
            SYSTEM_PROMPT,
            user_query
        ]
    )

    return response.text

@app.route('/user')
def user_page():
    if 'user' not in session:
        return redirect(url_for('home'))

    # Get full user data from DB
    user = User.query.filter_by(username=session['user']).first()

    return render_template(
        'user.html',
        user=user,
        show_sidebar=True,
        active_page='user'
    )

@app.route('/chatBOT', methods=["POST", "GET"])
def chat_bot():
    if request.method == "GET":
        # Pass show_sidebar and active_page so the layout renders correctly
        return render_template(
            "chatbot.html",
            show_sidebar=True,
            active_page='chatbot'
        )

    if request.method == "POST":
        data = request.get_json()
        if not data or 'query' not in data:
            return jsonify({"reply": "No query provided"}), 400

        user_query = data.get("query")

        # Call your chatbot function (ensure it handles the Gemini API)
        try:
            bot_reply = chatbot(user_query)
        except Exception as e:
            print(f"Chatbot Error: {e}")
            bot_reply = "I'm having trouble connecting to the brain. Try again in a second!"

        return jsonify({"reply": bot_reply})


# 1. Global History Buffers
cpu_history = deque(maxlen=30)
memory_history = deque(maxlen=30)
disk_history = deque(maxlen=30)

# --- MAIN PAGE ROUTE ---
# This is the function the BuildError was looking for!
@app.route('/health')
def health_page():
    if 'user' not in session:
        return redirect(url_for('home'))
    # show_sidebar=True ensures the menu appears
    return render_template('health.html', active_page='health', show_sidebar=True)

# --- API ENDPOINTS ---

@app.route("/api/system-health")
def api_system_health():
    # Fetch metrics
    cpu = psutil.cpu_percent(interval=0.1) # Small interval prevents 0.0 readings
    memory = psutil.virtual_memory().percent
    disk = psutil.disk_usage('/').percent

    # Update global history
    cpu_history.append(cpu)
    memory_history.append(memory)
    disk_history.append(disk)

    # Status Logic
    def get_status(val, warn, crit):
        if val >= crit: return "Critical"
        if val >= warn: return "Warning"
        return "Good"

    cpu_status = get_status(cpu, 60, 80)
    mem_status = get_status(memory, 70, 85)
    disk_status = get_status(disk, 75, 90)

    # Determine overall status based on highest severity
    statuses = [cpu_status, mem_status, disk_status]
    if "Critical" in statuses:
        overall = "Critical"
    elif "Warning" in statuses:
        overall = "Warning"
    else:
        overall = "Good"

    return jsonify({
        "cpu_usage": cpu,
        "memory_usage": memory,
        "disk_usage": disk,
        "cpu_status": cpu_status,
        "memory_status": mem_status,
        "disk_status": disk_status,
        "overall_status": overall
    })

@app.route("/api/health-history")
def api_health_history():
    # Convert deques to lists so they are JSON serializable
    return jsonify({
        "cpu": list(cpu_history),
        "memory": list(memory_history),
        "disk": list(disk_history)
    })
@app.route('/process')
def process_page():
    if 'user' not in session:
        return redirect(url_for('home'))

    cpu = psutil.cpu_percent(interval=0.1)
    mem = psutil.virtual_memory().percent
    disk = psutil.disk_usage('/').percent

    top_cpu, top_mem = get_top_processes()

    # Generate charts
    bar_process_chart(
        top_cpu, "cpu",
        "CPU Utilization by Top 8 Processes",
        "cpu_process.png",
        "#38bdf8"
    )

    bar_process_chart(
        top_mem, "memory",
        "Memory Utilization by Top 8 Processes",
        "memory_process.png",
        "#22c55e"
    )

    return render_template(
        "process.html",
        cpu=cpu,
        mem=mem,
        disk=disk,
        time=datetime.now().strftime("%H:%M:%S"),
        show_sidebar=True,
        active_page='process'
    )



def get_top_processes(limit=8):
    processes = []
    for p in psutil.process_iter(['name', 'cpu_percent', 'memory_percent']):
        try:
            processes.append({
                "name": p.info['name'],
                "cpu": p.info['cpu_percent'],
                "memory": round(p.info['memory_percent'], 2)
            })
        except:
            pass

    top_cpu = sorted(processes, key=lambda x: x['cpu'], reverse=True)[:limit]
    top_mem = sorted(processes, key=lambda x: x['memory'], reverse=True)[:limit]
    return top_cpu, top_mem


def bar_process_chart(data, value_key, title, filename, color):
    names = [p['name'][:12] for p in data]
    values = [p[value_key] for p in data]

    plt.figure(figsize=(5, 3))
    plt.bar(names, values, color=color)
    plt.xticks(rotation=30, ha='right')
    plt.ylabel("Utilization %")
    plt.title(title)
    plt.tight_layout()
    plt.savefig(f"{CHART_PATH}/{filename}")
    plt.close()



def process():
    cpu = psutil.cpu_percent(interval=1)
    mem = psutil.virtual_memory().percent
    disk = psutil.disk_usage('/').percent

    top_cpu, top_mem = get_top_processes()

    # Process-wise utilization charts
    bar_process_chart(
        top_cpu, "cpu",
        "CPU Utilization by Top 8 Processes",
        "cpu_process.png",
        "#38bdf8"
    )

    bar_process_chart(
        top_mem, "memory",
        "Memory Utilization by Top 8 Processes",
        "memory_process.png",
        "#22c55e"
    )

    return render_template(
        "process.html",
        cpu=cpu,
        mem=mem,
        disk=disk,
        time=datetime.now().strftime("%H:%M:%S")
    )
if __name__ == '__main__':
    app.run(debug=True, port=5003)