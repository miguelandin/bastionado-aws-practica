from flask import Flask, request, session, redirect, g
import sqlite3, os

app = Flask(__name__)
app.secret_key = os.urandom(24)
DB = "/opt/webapp/app/datos.db"

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
    return g.db

@app.route("/")
def home():
    return '<h1>Portal Interno</h1><a href="/login">Acceder</a>'

# --- VULN 1 (BÁSICA): SQL Injection en el login ---
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form["usuario"]
        p = request.form["clave"]
        # Consulta vulnerable: concatenación directa
        q = f"SELECT id, usuario FROM usuarios WHERE usuario='{u}' AND clave='{p}'"
        cur = db().execute(q)
        row = cur.fetchone()
        if row:
            session["uid"] = row[0]
            return redirect(f"/perfil/{row[0]}")
        return "Credenciales incorrectas", 401
    return '''<form method="post">
        Usuario: <input name="usuario"><br>
        Clave: <input name="clave" type="password"><br>
        <button>Entrar</button></form>'''

# --- VULN 2 (INTERMEDIA): IDOR ---
@app.route("/perfil/<int:uid>")
def perfil(uid):
    if "uid" not in session:
        return redirect("/login")
    # Fallo: no comprueba que uid == session["uid"]
    row = db().execute(
        "SELECT usuario, email, notas FROM usuarios WHERE id=?", (uid,)
    ).fetchone()
    if row:
        return f"<h2>{row[0]}</h2>Email: {row[1]}<br>Notas: {row[2]}"
    return "No existe", 404

@app.teardown_appcontext
def cerrar(e):
    d = g.pop("db", None)
    if d: d.close()
