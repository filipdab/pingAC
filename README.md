# pingAC
skrypt do monitorowania

sudo nano /etc/systemd/system/ac-check.service //treść:

[Unit]
Description=Monitoring zaniku zasilania Raspberry Pi
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=filip
WorkingDirectory=/home/filip
ExecStart=/usr/bin/python3 /home/filip/AC.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target



sudo systemctl daemon-reload
sudo systemctl enable ac-check.service
sudo systemctl start ac-check.service
systemctl status ac-check.service




sudo systemctl restart ac-check.service
