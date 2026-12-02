# Práctica de Bastionado de Sistemas — Infraestructura vulnerable y bastionado en AWS

Despliegue de una infraestructura en AWS formada por un servidor Linux público (Ubuntu) y un servidor Windows con Active Directory en red privada, con vulnerabilidades intencionadas y el resto del sistema bastionado.

**Direccionamiento:**

| Máquina        | Rol                                  | Subred                        | IP privada   |
| -------------- | ------------------------------------ | ----------------------------- | ------------ |
| Ubuntu Server  | Servidor público (puerta de entrada) | `sub-public` (`10.0.1.0/24`)  | `10.0.1.10`  |
| Windows Server | Controlador de dominio (privado)     | `sub-private` (`10.0.2.0/24`) | `10.0.2.147` |

---

## 1. Creación de la red

### 1.1. Configuración de la VPC

1. Iniciamos sesión en AWS y creamos una VPC nueva con el nombre `vpc-bastion`.
2. Entramos en *Subnets* y creamos dos subredes: `sub-public` con CIDR `10.0.1.0/24` y `sub-private` con CIDR `10.0.2.0/24`.
3. En la subred `sub-public` → *Actions* → *Edit subnet settings* → habilitamos la asignación automática de IPv4 pública.
4. Creamos un Internet Gateway `bastion-gateway` y lo asociamos a la VPC.
5. Editamos la tabla de rutas asociada a `sub-public` para añadir la ruta `0.0.0.0/0` → `bastion-gateway`. La tabla de rutas de `sub-private` se deja **solo** con la ruta `local`, de modo que la red privada no tiene salida a Internet.
6. Si todo se hizo bien, `sub-public` debería quedar así:

![sub-public-details](../assets/sub-public-details.png)

### 1.2. Configuración de los Security Groups

1. Creamos un grupo de seguridad nuevo, `sec-bastion-public`, y le asignamos la VPC `vpc-bastion`.
2. Le añadimos las reglas de entrada: HTTPS `443` y SSH (puerto personalizado, ver apartado de bastionado) restringido a nuestra IP de administración.
3. Creamos otro grupo de seguridad, `sec-bastion-private`, asignándole también la VPC `vpc-bastion`.
4. Le añadimos la regla de entrada de RDP (`3389`) con origen el Security Group `sec-bastion-public` (solo el servidor Ubuntu puede llegar al RDP de Windows).
5. Deberíamos terminar con dos Security Groups como en la imagen:

![security-groups](../assets/security-groups.png)

---

## 2. Servidor público (Ubuntu)

### 2.1. Creación de la instancia

1. Creamos una nueva instancia EC2 con Ubuntu Server, tipo `t3.micro`, en `vpc-bastion` / `sub-public`, con el Security Group `sec-bastion-public`.
2. Descargamos el `.pem` creado, le ponemos permiso `400` y editamos nuestro `~/.ssh/config` con la siguiente entrada:

```bash
Host public-server
    Hostname <ip>
    User ubuntu
    IdentityFile ~/.ssh/bastion.pem
```

3. Nos conectamos con `ssh public-server`; si todo se hizo bien, podremos acceder:

![ubuntu-success](../assets/ubuntu-success.png)

### 2.2. Bastionado de la máquina

1. Actualizamos el sistema:

```bash
sudo apt update && sudo apt upgrade -y
```

2. En las reglas de `sec-bastion-public` añadimos el puerto personalizado de SSH (`Custom TCP 3555`) restringido a nuestra IP de administración, y eliminamos la regla del puerto 22.
3. Editamos el archivo `/etc/ssh/sshd_config`:

```bash
Port 3555
PermitRootLogin no
PasswordAuthentication no
```

4. Validamos la sintaxis con `sudo sshd -t` y reiniciamos el servicio con `sudo systemctl restart ssh`.
5. Si se hizo correctamente, el servicio escuchará en el puerto 3555:

![ssh-success](../assets/ssh-success.png)

6. *Nota:* en el `~/.ssh/config` podemos fijar `Port 3555` para no tener que indicar `-p` cada vez.
7. Finalmente configuramos el firewall del sistema:

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 3555/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status verbose
```

*Salida esperada:*

```text
To                         Action      From
--                         ------      ----
3555/tcp                   ALLOW IN    Anywhere
443/tcp                    ALLOW IN    Anywhere
3555/tcp (v6)              ALLOW IN    Anywhere (v6)
443/tcp (v6)               ALLOW IN    Anywhere (v6)
```

### 2.3. Creación del servicio web

1. Vamos a crear un servidor web usando [Flask](https://en.wikipedia.org/wiki/Flask_(web_framework)).
2. Creamos un nuevo usuario sin privilegios:

```bash
sudo useradd -r -s /usr/sbin/nologin -m -d /opt/webapp webapp
```

3. Instalamos las dependencias para Flask:

```bash
sudo apt install -y python3-venv python3-pip nginx
sudo mkdir -p /opt/webapp/app
```

4. Creamos el archivo `/opt/webapp/app/app.py` con las dos vulnerabilidades: [app.py](../assets/code/app.py).
5. Creamos el archivo `/opt/webapp/app/init_db.py` con la base de datos inicializada: [init_db.py](../assets/code/init_db.py).
6. Creamos el entorno virtual y establecemos sus permisos:

```bash
sudo python3 -m venv /opt/webapp/venv
sudo /opt/webapp/venv/bin/pip install flask gunicorn
sudo /opt/webapp/venv/bin/python /opt/webapp/app/init_db.py
sudo chown -R webapp:webapp /opt/webapp
sudo chmod -R 750 /opt/webapp
```

7. Definimos el servicio con `systemd` editando `/etc/systemd/system/webapp.service` con [este contenido](../assets/code/webapp.service).
8. Activamos el servicio:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now webapp
sudo systemctl status webapp
```

9. Generamos un certificado TLS autofirmado y configuramos Nginx en el puerto 443:

```bash
sudo mkdir -p /etc/nginx/ssl
sudo openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout /etc/nginx/ssl/lab.key -out /etc/nginx/ssl/lab.crt \
  -subj "/C=ES/O=Lab/CN=webapp.lab"
```

10. Creamos el archivo de configuración de Nginx en `/etc/nginx/sites-available/webapp`:

```nginx
server {
    listen 443 ssl;
    server_name _;
    ssl_certificate /etc/nginx/ssl/lab.crt;
    ssl_certificate_key /etc/nginx/ssl/lab.key;
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
    }
    location /resources/ {
        alias /opt/webapp/static/;
        autoindex off;
    }
}
```

11. Aplicamos los cambios en Nginx:

```bash
sudo ln -s /etc/nginx/sites-available/webapp /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx
```

12. Si todo se hizo bien, tendremos la web pública funcionando:

![public-web-success1](../assets/public-web-success1.png)

### 2.4. Vulnerabilidad web 1 — SQL Injection (acceso como `mike`)

- La vulnerabilidad es una inyección SQL en `/login`: introduciendo `1' OR '1'='1` como credencial se omite la autenticación y se accede al portal.
- Una vez autenticados, el endpoint `/perfil/3` (vulnerable a IDOR) muestra un usuario `mike` con su contraseña hasheada en MD5 (`f25a2fc72690b780b2a14e140ef6a9e0`). Al crackear el hash (resultado: `iloveyou`), obtenemos credenciales válidas para conectarnos por SSH con ese usuario.

![mike-credentials](../assets/mike-credentials.png)

### 2.5. Vulnerabilidad web 2 — Fichero oculto con metadatos (acceso como `guarroman`)

- Consiste en un fichero escondido en un directorio oculto que se localiza mediante fuzzing de directorios. Al revisar sus metadatos encontramos un comentario de usuario con una [URL de Google Maps](https://www.google.es/maps/place/23210+Guarrom%C3%A1n,+Ja%C3%A9n/@38.1837445,-3.6921592,16z/data=!3m1!4b1!4m6!3m5!1s0xd6e9e99ed5290c1:0x3a15d3cf3f7c22d!8m2!3d38.1837566!4d-3.6864121!16s%2Fm%2F02z7dcy?entry=ttu&g_ep=EgoyMDI2MTEyMy4wIKXMDSoASAFQAw%3D%3D) que apunta a la localidad de Guarromán: el nombre del usuario es `guarroman` y la contraseña `23210`.

Imagen con los metadatos:

![ssh-password](../assets/ssh-password.jpg)

- Para habilitar este acceso editamos `/etc/ssh/sshd_config` permitiendo autenticación por contraseña solo para ese usuario:

```bash
Match User guarroman
    PasswordAuthentication yes
    PubkeyAuthentication no
```

- Creamos el usuario:

```bash
sudo useradd -m -s /bin/bash guarroman
echo 'guarroman:23210' | sudo chpasswd
```

- Validamos y reiniciamos el servicio SSH:

```bash
sudo sshd -t && sudo systemctl restart ssh
```

- Colocamos la imagen en el directorio servido por la web:

```bash
sudo mkdir -p /opt/webapp/static/backup
sudo mv password.jpg /opt/webapp/static/backup/
```

- Si funciona, debería verse así:

![public-web-success](../assets/public-web-success.png)

### 2.6. Escalado de privilegios (configuración insegura de sudo)

1. Para la vulnerabilidad de escalado, otorgamos a cualquier usuario permiso de ejecutar como root los binarios `find` y `vim`, que permiten abrir una shell nueva y, por tanto, escalar a root:

```bash
echo 'ALL ALL=(ALL) NOPASSWD: /usr/bin/find, /usr/bin/vim' | sudo tee /etc/sudoers.d/lab-escalado
sudo chmod 440 /etc/sudoers.d/lab-escalado
sudo visudo -c
```

2. El escalado es tan sencillo como revisar con `sudo -l` qué binarios tienen estos permisos y, según el caso:

```bash
sudo /usr/bin/find . -exec /bin/bash \; -quit   # para find
sudo /usr/bin/vim -c ':!/bin/bash'              # para vim
```

### 2.7. Reducción de servicios

1. Revisamos qué servicios están activos:

```bash
systemctl list-units --type=service --state=running
```

2. Deshabilitamos los servicios innecesarios para reducir la superficie de exposición:

```bash
sudo systemctl disable --now ModemManager.service   # gestiona módems: no hay
sudo systemctl disable --now multipathd.service      # almacenamiento multipath: no se usa
sudo systemctl disable --now acpid.service           # eventos ACPI: irrelevante en cloud
sudo systemctl disable --now udisks2.service         # automontaje de discos: sin GUI, sobra
```

---

## 3. Servidor privado (Windows Server + Active Directory)

### 3.1. Creación y conexión del EC2 Windows Server

1. Creamos una nueva instancia con Windows Server, tipo `t2.medium`, en `vpc-bastion` / `sub-private`, con el Security Group `sec-bastion-private`:

![windows-server](../assets/windows-server.png)

2. Obtenemos la contraseña del administrador en *Actions* → *Security* → *Get Windows Password* → *Upload private key file*, subiendo el `.pem` asociado a la instancia para desencriptar la contraseña:

![win-passwd](../assets/win-passwd.png)

3. Como la instancia está en una red aislada, para conectarnos por RDP montamos un túnel SSH a través del `public-server`:

```bash
ssh -L 13389:10.0.2.147:3389 public-server
```

4. Usamos FreeRDP con un archivo `window.rdp` con la siguiente estructura:

```ini
full address:s:127.0.0.1:13389
username:s:Administrator
domain:s:BASTION.LOCAL
dynamic resolution:i:1
redirectclipboard:i:1
password:s:<contraseña del administrador>
```

5. Ejecutamos `xfreerdp ~/.freerdp/window.rdp` y accedemos al escritorio:

![windows-connection](../assets/windows-connection.png)

### 3.2. Creación del Active Directory

1. Abrimos *Server Manager* y cambiamos el nombre del equipo a `DC`:

![dc-new-name](../assets/dc-new-name.png)

2. Vamos a *Manage* → *Add Roles and Features*. Aceptamos todo hasta el paso *Server Roles*, donde seleccionamos *Active Directory Domain Services*:

![dc-set-ad](../assets/dc-set-ad.png)

3. Tras *Confirmation* → *Install*, promovemos la máquina a controlador de dominio con *Promote this server to a domain controller*.
4. En la ventana de configuración seleccionamos *Add a new forest* y como dominio usamos `BASTION.LOCAL`.
5. En *Domain Controller Options* establecemos la contraseña de DSRM (`Password123..` en esta práctica; no recomendable en un despliegue real).
6. No seleccionamos *DNS delegation* y en *NetBIOS domain name* ponemos `BASTION`.
7. Avanzamos en el resto de pasos e iniciamos la instalación. El script de despliegue del AD se verá parecido a esto:

```powershell
#
# Windows PowerShell script for AD DS Deployment
#
Import-Module ADDSDeployment
Install-ADDSForest `
-CreateDnsDelegation:$false `
-DatabasePath "C:\Windows\NTDS" `
-DomainMode "WinThreshold" `
-DomainName "BASTION.LOCAL" `
-DomainNetbiosName "BASTION" `
-ForestMode "WinThreshold" `
-InstallDns:$true `
-LogPath "C:\Windows\NTDS" `
-NoRebootOnCompletion:$false `
-SysvolPath "C:\Windows\SYSVOL" `
-Force:$true
```

8. El servidor se reinicia (tarda un rato) y, al reconectar, tendremos las herramientas de AD en *Server Manager* → *Tools* → *Active Directory Users and Computers*:

![dc-working-ad](../assets/dc-working-ad.png)

### 3.3. Creación de cuentas de dominio y Kerberos

1. Desde PowerShell creamos las siguientes cuentas.

Cuenta de dominio sin privilegios:

```powershell
New-ADUser -Name "Carlos Ruiz" -SamAccountName cruiz `
  -AccountPassword (ConvertTo-SecureString "Lab2024.web" -AsPlainText -Force) `
  -Enabled $true
```

Cuenta AS-REP Roasting (contraseña fuerte, resiste a rockyou):

```powershell
New-ADUser -Name "Servicio Backup" -SamAccountName svc_backup `
  -AccountPassword (ConvertTo-SecureString "7Kp$mX9#qL2vR8@w" -AsPlainText -Force) `
  -Enabled $true
Set-ADAccountControl -Identity svc_backup -DoesNotRequirePreAuth $true
Add-ADGroupMember -Identity "Domain Admins" -Members svc_backup
```

Cuenta Kerberoasting (contraseña débil, cae con rockyou):

```powershell
New-ADUser -Name "Servicio SQL" -SamAccountName svc_sql `
  -AccountPassword (ConvertTo-SecureString "ZAQ!1qaz" -AsPlainText -Force) `
  -Enabled $true
setspn -S MSSQLSvc/<NOMBRE-DC>.bastion.local:1433 svc_sql
Add-ADGroupMember -Identity "Domain Admins" -Members svc_sql
```

2. Comprobamos que las cuentas están bien configuradas:

```powershell
Get-ADUser svc_backup -Properties DoesNotRequirePreAuth | Select DoesNotRequirePreAuth   # debe ser True
setspn -L svc_sql    # debe listar el SPN MSSQLSvc
```

![dc-accounts](../assets/dc-accounts.png)

### 3.4. Web interna en IIS

1. Abrimos PowerShell como administrador y ejecutamos el script que instala IIS y crea la página:

```powershell
Install-WindowsFeature Web-Server -IncludeManagementTools

@"
<html><body style='font-family:sans-serif'>
<h1>Portal Interno - BASTION.LOCAL</h1>
<p>Acceso de servicio (cuenta temporal de consulta):</p>
<ul>
  <li>Usuario: cruiz</li>
  <li>Contrasena: Lab2024.web</li>
</ul>
</body></html>
"@ | Out-File -Encoding utf8 C:\inetpub\wwwroot\index.html

# Para que IIS sirva index.html en la raíz y no la página por defecto:
Remove-Item C:\inetpub\wwwroot\iisstart.htm -ErrorAction SilentlyContinue
```

![dc-web-created](../assets/dc-web-created.png)

2. Configuramos el firewall de Windows:

```powershell
New-NetFirewallRule -DisplayName "HTTP-In-Lab" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow
```

3. En el Security Group `sec-bastion-private` añadimos la regla de entrada para TCP `80` con origen el Security Group `sec-bastion-public`.
4. Desde el `public-server` (Ubuntu) hacemos un `curl` a la IP privada del `private-server` (Windows) para comprobar que la web responde:

![dc-web-working](../assets/dc-web-working.png)

### 3.5. Bastionado de Windows

1. Activamos Windows Defender Firewall en los tres perfiles:

```powershell
Get-NetFirewallProfile | Select Name, Enabled
Set-NetFirewallProfile -Profile Domain,Public,Private -Enabled True
```

2. Establecemos la política de contraseñas y bloqueo de cuentas del dominio:

```powershell
Get-ADDefaultDomainPasswordPolicy
Set-ADDefaultDomainPasswordPolicy -Identity bastion.local `
  -MinPasswordLength 12 -ComplexityEnabled $true `
  -LockoutThreshold 5 -LockoutDuration 00:15:00 -LockoutObservationWindow 00:15:00
```

3. Activamos la auditoría de registros para generar evidencias:

```powershell
auditpol /set /category:"Logon/Logoff" /success:enable /failure:enable
auditpol /set /category:"Account Logon" /success:enable /failure:enable
auditpol /get /category:"Logon/Logoff","Account Logon"
```

4. Desactivamos la cuenta de invitado y comprobamos quién está en Domain Admins:

```powershell
Get-ADUser Guest | Disable-ADAccount           # Guest deshabilitada
Get-ADGroupMember "Domain Admins"              # solo deben estar Administrator + las 2 cuentas del escenario
```

Finalmente, el resultado del bastionado:

![dc-hardenned|700](../assets/dc-hardenned.png)
