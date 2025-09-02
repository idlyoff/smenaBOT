#!/bin/bash
# Установка и настройка ngrok для callback сервера

# Скачать ngrok
wget https://bin.equinox.io/c/bNyj1mQVY4c/ngrok-v3-stable-linux-amd64.tgz
tar -xzf ngrok-v3-stable-linux-amd64.tgz
sudo mv ngrok /usr/local/bin/

# Настроить автозапуск
echo "#!/bin/bash" > start_ngrok.sh
echo "ngrok http 8080" >> start_ngrok.sh
chmod +x start_ngrok.sh

echo "Ngrok установлен. Запустите: ./start_ngrok.sh"