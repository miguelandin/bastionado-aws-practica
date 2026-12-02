# Versión en sucio de la práctica para pasar luego a limpio

### Creación de la red
##### Configuración de la VPC
1. Iniciamos sesión en _aws_ y creamos una VPC nueva con el nombre _vpc-bastion_.
3. Vamos a editar subnets y creamos dos subredes: _sub-public_ con CIDR `10.0.1.0/24` y _sub-private_ con CIDR `10.0.2.0/24`.
4. En la subnet _sub-public_ → acciones → editar → habilitamos la asignación automática de IPv4 pública.
5. Creamos un internet gateway _bastion-gateway_ que asociamos a _sub_plubic_.
6. Editamos las rutas _bastion-gateway_ para que tenga `0.0.0.0/0` en la interfaz de red.
7. Si todo se hizo bien debería de quedar _sub-public_ tal que así [sub-public-details](../assets/sub-public-details.png)

##### Configuración del security group
1. Creamos un grupo de seguridad nuevo, _sec-bastion-public_ y le asignamos la VPC creada _vpc-bastion_.
2. Le ponemos las inbound rules de https 443 y ssh 22 a `0.0.0.0/0`.
3. Creamos otro grupo de seguridad con el nombre _sec-bastion-private_, asignando la VPC _vpc-bastion_.
4. Le ponemos la inbound rule de permitir el tráfico RDP proveniente de `10.0.1.0/24`.
5. Deberias de terminar con dos security groups como en la imagen [security-groups](../assets/security-groups.png).

### Servidor público
##### Creación de la instancia
1. Creamos una nueva instancia EC2 con ubuntu server, t3.micro, _vpc-bastion_, _sub-public_, _sec_bastino-public_.
2. Descargamos el `.pem` creado, ponemos el permiso 400 y editamos nuestro archivo de `.ssh/config` con la siguiente norma:
```bash
Host public-server
    Hostname <ip>
    User ubuntu
    IdentityFile ~/.ssh/bastion.pem
```
3. Nos conectamos con `ssh public-server` y si todo se hizo bien nos podremos conectar [evidencia](../assets/ubuntu-success.png).

##### Bastionado de la máquina
1. Actualizamos el sistema `sudo apt update && sudo apt upgrade -y`.
2. En las reglas del security group _sec-bastion-public_ ponemos custom TCP 3555 a `0.0.0.0/0`.
3. Con nuestro IDE favorito editamos el archivo `/etc/ssh/sshd_config` y ponemos:
```bash
Port 3555
PermitRootLogin no
PasswordAuthentication no
```
4. Validamos que esté bien escrito con sudo `sshd -t` y reiniciamos ssh con `sudo systemctl restart ssh`.
5. Si se ha hecho correctamente saldrá esto: [evidencia](../assets/ssh-success.png)
6. Protip: En el archivo de configuración de ssh podemos poner `Port 3555` para no tener que poner `-p` todo el rato.
7. Finalemente configuramos el firewall rápidamente escribiendo lo siguiente:
```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 3555/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status verbose
```
*expected output*
```java
To                         Action      From
--                         ------      ----
3555/tcp                   ALLOW IN    Anywhere                  
443/tcp                    ALLOW IN    Anywhere                  
3555/tcp (v6)              ALLOW IN    Anywhere (v6)             
443/tcp (v6)               ALLOW IN    Anywhere (v6) 
```
##### Creación del servicio web
1. Vamos a crear un servidor web usando [Flask](https://en.wikipedia.org/wiki/Flask_(web_framework)).
2. Creamos un nuevo usuario sin privilegios:
```bash
sudo useradd -r -s /usr/sbin/nologin -m -d /opt/webapp webapp
```
3. Instalamos las dependencias para flask:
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
7. Establecemos el servicio con `systemd` editando el archivo `/etc/systemd/system/webapp.service` con [este contenido](../assets/code/webapp.service)
8. Activamos el demonio del servicio definido:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now webapp
sudo systemctl status webapp
```
9. Le damos certificado TLS autofirmado y ponemos nginx en el puerto 443:
```bash
sudo mkdir -p /etc/nginx/ssl
sudo openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout /etc/nginx/ssl/lab.key -out /etc/nginx/ssl/lab.crt \
  -subj "/C=ES/O=Lab/CN=webapp.lab"
```

10. Creamos el archivo de configuración de nginx en `/etc/nginx/sites-available/webapp` y ponemos el siguiente contenido:
```bash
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

11. Establecemos los cambios en `nginx`:
```bash
sudo ln -s /etc/nginx/sites-available/webapp /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx
```

12. Si todo se hizo bien tendremos una salida como [esta](../assets/public-web-success1.png):

##### Explicación de la vulnerabilidad difícil
- La vulnerabilidad es un _SQL injection_ en el que si pones `1' OR '1'='1` en `/login, podrás entrar al directorio.
- Una vez dentro del directorio, si haces /login/3 aparecerá un usuario con contraseña hasheada (`f25a2fc72690b780b2a14e140ef6a9e0`) la cual una vez crackeada (`iloveyou`), se podrá usar para conectarse por ssh con ese usuario ([SQL injection result](../assets/mike-credentials.png))

##### Explicación de la vulnerabilidad difícil
- La vulnerabilidad difícil consiste en un archivo escondido [este](../assets/ssh-password.jpg) en un directorio oculto el cual, mirando sus metadatos, podemos ver que hay un comentario de usuario en el pone una [url de google maps](https://www.google.es/maps/place/23210+Guarrom%C3%A1n,+Ja%C3%A9n/@38.1837445,-3.6921592,16z/data=!3m1!4b1!4m6!3m5!1s0xd6e9e99ed5290c1:0x3a15d3cf3f7c22d!8m2!3d38.1837566!4d-3.6864121!16s%2Fm%2F02z7dcy?entry=ttu&g_ep=EgoyMDI2MTEyMy4wIKXMDSoASAFQAw%3D%3D) en el cual se dice el nombre del usuario guarroman con contraseña 23210.

- Para ello se edita el archivo `etc/ssh/sshd_config` para que permita autenticación con contraseña para el usuario guarroman:
```bash
Match User guarroman
    PasswordAuthentication yes
    PubkeyAuthentication no
```

- Añadimos el usuario nuevo:
```bash
sudo useradd -m -s /bin/bash guarroman
echo 'guarroman:23210' | sudo chpasswd
```

- Validamos y reiniciamos el servicio ssh:
```bash
sudo sshd -t && sudo systemctl restart ssh
```

- Ponemos la imagen:
```bash
sudo mkdir -p /opt/webapp/static/backup
sudo mv password.jpg /opt/webapp/static/backup/
```

-  Si funciona debería de salir [así](../assets/public-web-success.png).

##### Limpieza y creación de vulnerabilidades de escalado de privilegios
1. Para hacer una vulnerabilidad de escalado de privilegios, vamos a otorgar permisos de ejecutar como root por cualquier usuario a los binarios `find` y `vim` los cuales pueden abrir una terminal nueva, y por tanto, escalar a root:
```bash
echo 'ALL ALL=(ALL) NOPASSWD: /usr/bin/find, /usr/bin/vim' | sudo tee /etc/sudoers.d/lab-escalado
sudo chmod 440 /etc/sudoers.d/lab-escalado
sudo visudo -c
```

2. Ahora para hacer el escalado es tan fácil como hacer `sudo -l` para ver que binarios tienen estos perimsos y dependiendo del caso:
```bash
sudo /usr/bin/find . -exec /bin/bash \; -quit # para find
sudo /usr/bin/vim -c ':!/bin/bash' # para vim
```
3. Miramos que servicios tenemos activos con `systemctl`:
```bash
systemctl list-units --type=service --state=running
```
*output*
```md
  UNIT                                           LOAD   ACTIVE SUB     DESCRIPTION                                                   
  acpid.service                                  loaded active running ACPI event daemon
  chrony.service                                 loaded active running chrony, an NTP client/server
  cron.service                                   loaded active running Regular background program processing daemon
  dbus.service                                   loaded active running D-Bus System Message Bus
  getty@tty1.service                             loaded active running Getty on tty1
  irqbalance.service                             loaded active running irqbalance daemon
  ModemManager.service                           loaded active running Modem Manager
  multipathd.service                             loaded active running Device-Mapper Multipath Device Controller
  networkd-dispatcher.service                    loaded active running Dispatcher daemon for systemd-networkd
  nginx.service                                  loaded active running A high performance web server and a reverse proxy server
  polkit.service                                 loaded active running Authorization Manager
  rsyslog.service                                loaded active running System Logging Service
  serial-getty@ttyS0.service                     loaded active running Serial Getty on ttyS0
  snap.amazon-ssm-agent.amazon-ssm-agent.service loaded active running Service for snap application amazon-ssm-agent.amazon-ssm-agent
  snapd.service                                  loaded active running Snap Daemon
  ssh.service                                    loaded active running OpenBSD Secure Shell server
  systemd-journald.service                       loaded active running Journal Service
  systemd-logind.service                         loaded active running User Login Management
  systemd-networkd.service                       loaded active running Network Management
  systemd-resolved.service                       loaded active running Network Name Resolution
  systemd-udevd.service                          loaded active running Rule-based Manager for Device Events and Files
  udisks2.service                                loaded active running Disk Manager
  unattended-upgrades.service                    loaded active running Unattended Upgrades Shutdown
  user@1000.service                              loaded active running User Manager for UID 1000
  webapp.service                                 loaded active running Flask webapp
```
4. Para terminar con el EC2 de ubuntu server vamos a deshabilitar los siguientes servicios innecesarios:
```bash
sudo systemctl disable --now ModemManager.service   # gestiona módems: no hay
sudo systemctl disable --now multipathd.service      # almacenamiento multipath: no usas
sudo systemctl disable --now acpid.service           # eventos ACPI: irrelevante en cloud
sudo systemctl disable --now udisks2.service         # automontaje de discos: sin GUI, sobra
```

### Active Directory
##### Creación y conexción del EC2 Windows Server
1. Creamos una nueva instancia con windows server 2019, t2.medium, _vpc-bastion_, _sub-private_, _sec-bastion-private_. Nos debería de quedar [así](../assets/windows-server.png)
2. Sacamos la contraseña del admin en Actions→Security→Get Windows Password→Upload
private key file. Aquí subimos el file.pem al que hemos asociado la instancia para decript
la contraseña: [password](../assets/win-passwd.png)
3. Ahora que tenemos la instancia creada, con acceso a su contraseña y el puerto RDP (mirar el security group asociado si no lo tienes), nos conectaremos a la máquina. Como estoy en Linux, usaré [freerd](https://www.freerdp.com/) para conectarme. Para hacer más cómodo su uso usare un archivo llamado window.rdp con la siguiente estructura:
```bash
full address:s:127.0.0.1:13389
username:s:Administrator
domain:s:BASTION.LOCAL
dynamic resolution:i:1
redirectclipboard:i:1
password:s:XN%FNkn7K!W44oTgdt5h7t9F2.jlSmSE
```
3. Como el windows server se encuentra en una red aislada, para poder conectarnos a este por rdp, hay que hacer un túnel ssh con el public-server:
```bash
ssh -L 13389:10.0.2.10:3389 public-server
```

4. Ahora hacemos `xfreerdp ~/.freerdp/window.rdp y nos saldría esto [windows](../assets/windows-connection.png).

##### Creación del active directory
1. Abrimos Server Manager y le cambiamos el nombre a `DC` [example](../assets/dc-new-name.png)

2. Ahora vamos a Mange→Add Roles and Features. Aceptamos todo hasta el paso Server Roles donde seleccionamos Active Directory Domain Services :[example](../assets/dc-set-ad.png)

3. Tras el paso de Confirmation→Install, hay que promover la máquina a controlador de dominio. Para ello, tras la instalación, en resultados le damos a `Promote this server to a domain controller`.

4. Se nos abrirá una ventana de configuración del despliegue. Seleccionamos `Add new forest` y de dominio, en mi caso, lo he llamado `BATION.LOCAL`.

5. Luego en la siguiente pestaña, Domain Controller Options, ponemos una contraseña. `Password123..` es la que voy a usar para esta práctica (no recomendado para un despliegue real).

6. No seleccionamos `DNS delegation` y en `NETBios domain` ponemos un nombre (por ejemplo: `BASTION`).

7. Damos a siguiente al resto y comenzamos la instalación. El script de instalación del AD debería de verse algo como esto:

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

8. El servidor se reiniciará (tarda un buen rato) y cuando nos volvemos a conectar tendremos herramientas de AD: Server Manager→Tools→Active Directory Users and Computers. [evidence](../assets/dc-working-ad.png)

##### Creación de cuentas de dominio y Kerberos
1. En la powershell creamos los siguientes cuentas:
Cuenta de dominio sin privilegios.
```powershell
New-ADUser -Name "Carlos Ruiz" -SamAccountName cruiz `
  -AccountPassword (ConvertTo-SecureString "Lab2024.web" -AsPlainText -Force) `
  -Enabled $true
```

Cuenta AS-REP Roasting (contraseña `7Kp$mX9#qL2vR8@w`).
```powershell
New-ADUser -Name "Servicio Backup" -SamAccountName svc_backup `
  -AccountPassword (ConvertTo-SecureString "7Kp$mX9#qL2vR8@w" -AsPlainText -Force) `
  -Enabled $true
Set-ADAccountControl -Identity svc_backup -DoesNotRequirePreAuth $true
Add-ADGroupMember -Identity "Domain Admins" -Members svc_backup
```
Cuenta Kerberoasting (contraseña `ZAQ!1qaz`)
```powershell
New-ADUser -Name "Servicio SQL" -SamAccountName svc_sql `
  -AccountPassword (ConvertTo-SecureString "ZAQ!1qaz" -AsPlainText -Force) `
  -Enabled $true
setspn -S MSSQLSvc/BASTION.bastion.local:1433 svc_sql
Add-ADGroupMember -Identity "Domain Admins" -Members svc_sql
```
2. Ahora comprovamos que esté bien con el siguiente comando:
```powershell
Get-ADUser svc_backup -Properties DoesNotRequirePreAuth | Select DoesNotRequirePreAuth   # debe ser True
setspn -L svc_sql    # debe listar el SPN MSSQLSvc
```
Deberías de esperar esto [example](../assets/dc-accounts.png)

###### Web interna en IIS
1. Abrimos una powershell como admin y ejecutamos el siguiente script que instala IIS  y crea la página web:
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

# Para que IIS sirva tu index.html en la raiz y no la pagina por defecto:
Remove-Item C:\inetpub\wwwroot\iisstart.htm -ErrorAction SilentlyContinue
```
[evidence](../assets/dc-web-created.png)


2. Ahora configuramos el firewall de windows:
```powershell
New-NetFirewallRule -DisplayName "HTTP-In-Lab" -Direction Inbound -Protocol TCP -LocalPort 80 -Action Allow
```
3. En el security group _sec-bastion-private_ añadimos la inbound rule desde la _sub-public_ para TCP 80.

4. Desde el _public-server_ (el Ubuntu Server) hacemos un curl a la ip de _private-server_ (el Sindows Server) para comprobar que funcione la web creada:[evidence](../assets/dc-web-working.png)

##### Bastinado del Windows
1. Activamos el Windows Firewall Defender en los tres perfiles:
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

3. Activar auditoría de registros para generar evidencias:
```powershell
auditpol /set /category:"Logon/Logoff" /success:enable /failure:enable
auditpol /set /category:"Account Logon" /success:enable /failure:enable
auditpol /get /category:"Logon/Logoff","Account Logon"
```

4. Desactivar cuenta invitiado y comprobar quienes estan 
```powershell
Get-ADUser Guest | Disable-ADAccount           # Guest deshabilitada
Get-ADGroupMember "Domain Admins"              # revisa quién es admin: solo deben estar Administrator + tus 2 cuentas del escenario
```

Finalmente nos tendría que salir [esto](../assets/dc-hardenned.png)
