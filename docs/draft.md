# Versión en sucio de la práctica para pasar luego a limpio

### Creación de la red
##### Configuración de la VPC
1. Iniciamos sesión en _aws_ y creamos una VPC nueva con el nombre _vpc-bastion_.
3. Vamos a editar subnets y creamos dos subredes: _sub-public_ con CIDR `10.0.1.0/24` y _sub-private_ con CIDR `10.0.2.0/24`.
4. En la subnet _sub-public_ → acciones → editar → habilitamos la asignación automática de IPv4 pública.
5. Creamos un internet gateway _bastion-gateway_ que asociamos a _sub_plubic_.
6. Editamos las rutas _bastion-gateway_ para que tenga `0.0.0.0/0` en la interfaz de red.
7. Si todo se hizo bien debería de quedar _sub-public_ tal que así [sub-public-details](assets/sub-public-details.png)

##### Configuración del security group
1. Creamos un grupo de seguridad nuevo, _sec-bastion-public_ y le asignamos la VPC creada _vpc-bastion_.
2. Le ponemos las inbound rules de https 443 y ssh 22 a `0.0.0.0/0`.
3. Creamos otro grupo de segurido con el nombre _sec-bastion-public_, asignando la VPC _vpc-bastion_.
4. Le ponemos la inbound rule de permitir todo el tráfico proveniente de `10.0.1.0/24`.
5. Deberias de terminar con dos security groups como en la imagen [security-groups](assets/security-groups.png).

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
3. Nos conectamos con `ssh public-server` y si todo se hizo bien nos podremos conectar [evidencia](assets/ubuntu-success.png).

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
5. Si se ha hecho correctamente saldrá esto: [evidencia](assets/ssh-success.png)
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
4. Creamos el archivo `/opt/webapp/app/app.py` con las dos vulnerabilidades: [app.py](assets/code/app.py).
5. Creamos el archivo `/opt/webapp/app/init_db.py` con la base de datos inicializada: [init_db.py](assets/code/init_db.py).
6. Creamos el entorno virtual y establecemos sus permisos:
```bash
sudo python3 -m venv /opt/webapp/venv
sudo /opt/webapp/venv/bin/pip install flask gunicorn
sudo /opt/webapp/venv/bin/python /opt/webapp/app/init_db.py
sudo chown -R webapp:webapp /opt/webapp
sudo chmod -R 750 /opt/webapp
```
7. Establecemos el servicio con `systemd` editando el archivo `/etc/systemd/system/webapp.service` con [este contenido](assets/code/webapp.service)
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

12. Si todo se hizo bien tendremos una salida como [esta](assets/public-web-success1.png):

##### Explicación de la vulnerabilidad difícil
- La vulnerabilidad es un _SQL injection_ en el que si pones `1' OR '1'='1` en `/login, podrás entrar al directorio.
- Una vez dentro del directorio, si haces /login/3 aparecerá un usuario con contraseña hasheada (`f25a2fc72690b780b2a14e140ef6a9e0`) la cual una vez crackeada (`iloveyou`), se podrá usar para conectarse por ssh con ese usuario.

##### Explicación de la vulnerabilidad difícil
- La vulnerabilidad difícil consiste en un archivo escondido [este](assets/ssh-password.jpg) en un directorio oculto el cual, mirando sus metadatos, podemos ver que hay un comentario de usuario en el pone una [url de google maps](https://www.google.es/maps/place/23210+Guarrom%C3%A1n,+Ja%C3%A9n/@38.1837445,-3.6921592,16z/data=!3m1!4b1!4m6!3m5!1s0xd6e9e99ed5290c1:0x3a15d3cf3f7c22d!8m2!3d38.1837566!4d-3.6864121!16s%2Fm%2F02z7dcy?entry=ttu&g_ep=EgoyMDI2MTEyMy4wIKXMDSoASAFQAw%3D%3D) en el cual se dice el nombre del usuario guarroman con contraseña 23210.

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

-  Si funciona debería de salir [así](assets/public-web-success.png).
