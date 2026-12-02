import sqlite3
c = sqlite3.connect("/opt/webapp/app/datos.db")
c.execute("CREATE TABLE usuarios (id INTEGER PRIMARY KEY, usuario TEXT, clave TEXT, email TEXT, notas TEXT)")
c.executemany("INSERT INTO usuarios (usuario,clave,email,notas) VALUES (?,?,?,?)", [
    ("jgarcia", "Primavera2024", "jgarcia@lab.local", "Usuario estándar"),
    ("admin", "R3dL4b!2024_X", "admin@lab.local", "CUENTA ADMIN - no exponer"),
    ("mike", "-", "mike@lab.local",
     "Credencial SSH (MD5): f25a2fc72690b780b2a14e140ef6a9e0"),
])
c.commit()
c.close()
print("DB creada")
