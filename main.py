import sys
import os
import paramiko
import threading
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QGridLayout,
    QLabel, QLineEdit, QPushButton, QGroupBox, QRadioButton,
    QTextEdit, QStatusBar, QMessageBox, QFileDialog
)
from PyQt6.QtCore import QObject, pyqtSignal, QThread

# --- The Bash Script to be executed on the server ---
# This script is embedded directly into the Python application.
# It no longer includes the "www" subdomain.
SETUP_SCRIPT = """
#!/bin/bash

# A script to automate Nginx reverse proxy setup with Let's Encrypt SSL

# --- FUNCTIONS ---

# Function to setup an initial Nginx config for Certbot validation
setup_initial_nginx() {
    echo "--> Setting up initial Nginx config for $1..."

    # Define the Nginx configuration content
    NGINX_CONF="server {
    listen 80;
    server_name $1;

    location / {
        proxy_pass http://127.0.0.1:$2;
        proxy_set_header Host \\$host;
        proxy_set_header X-Real-IP \\$remote_addr;
        proxy_set_header X-Forwarded-For \\$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \\$scheme;
    }
}"

    # Write the configuration to a temporary file first
    echo "$NGINX_CONF" > /tmp/nginx_$1.conf

    # Use sudo to move the temporary file into the final location
    sudo mv /tmp/nginx_$1.conf /etc/nginx/sites-available/$1

    # Enable the site by creating/updating the symbolic link.
    sudo ln -s -f /etc/nginx/sites-available/$1 /etc/nginx/sites-enabled/

    # Test Nginx configuration and restart the service.
    echo "--> Testing Nginx configuration..."
    sudo nginx -t
    if [ $? -ne 0 ]; then
        echo "E:Nginx configuration test failed. Aborting."
        exit 1
    fi

    echo "--> Restarting Nginx..."
    sudo systemctl restart nginx
}

# Function to setup SSL with Certbot
setup_ssl() {
    echo "--> Requesting SSL certificate for $1 using Certbot..."
    
    # The "www" domain is removed from the certbot command
    sudo certbot --nginx -d $1 --agree-tos --email $3 --non-interactive --redirect

    if [ $? -eq 0 ]; then
        echo "--> SSL setup completed successfully."
    else
        echo "E:SSL setup failed. Please check the Certbot errors above."
        exit 1
    fi
}

# --- MAIN EXECUTION ---

DOMAIN=$1
PORT=$2
EMAIL=$3

echo "--- Nginx & SSL Automation Script ---"

# 1. Basic input validation
if [[ -z "$DOMAIN" || -z "$PORT" || -z "$EMAIL" ]]; then
    echo "E:Domain, Port, and Email cannot be empty. Exiting."
    exit 1
fi

# 2. Run setup functions
echo "--> Updating package lists and installing dependencies..."
sudo apt-get update -y
sudo apt-get install -y nginx certbot python3-certbot-nginx ufw

echo "--> Configuring firewall..."
sudo ufw allow 'Nginx Full'

setup_initial_nginx "$DOMAIN" "$PORT"
setup_ssl "$DOMAIN" "$PORT" "$EMAIL"

# 3. Final steps
sudo systemctl enable nginx

echo "---"
echo "✅ All done! Your site https://$DOMAIN should now be live and secured with SSL."
"""

class SSHWorker(QObject):
    """
    Worker thread to handle the SSH connection and script execution
    to prevent the UI from freezing.
    """
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str) # success, message

    def __init__(self, credentials):
        super().__init__()
        self.credentials = credentials
        self.ssh = None

    def run(self):
        try:
            self.log_signal.emit("--> Attempting to connect to server...")
            self.ssh = paramiko.SSHClient()
            self.ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())

            if self.credentials['auth_method'] == 'pem':
                # Using PEM key for authentication
                pem_key_path = self.credentials['pem_path']
                if not os.path.exists(pem_key_path):
                    raise FileNotFoundError(f"PEM key file not found at: {pem_key_path}")
                pkey = paramiko.RSAKey.from_private_key_file(pem_key_path)
                self.ssh.connect(
                    hostname=self.credentials['host'],
                    port=int(self.credentials['port']),
                    username=self.credentials['user'],
                    pkey=pkey,
                    timeout=15
                )
            else:
                # Using password for authentication
                self.ssh.connect(
                    hostname=self.credentials['host'],
                    port=int(self.credentials['port']),
                    username=self.credentials['user'],
                    password=self.credentials['password'],
                    timeout=15
                )
            
            self.log_signal.emit("--> Connection successful.")
            self.execute_deployment()

        except Exception as e:
            error_message = f"E:Connection Failed: {e}"
            self.log_signal.emit(error_message)
            self.finished_signal.emit(False, error_message)
        finally:
            if self.ssh:
                self.ssh.close()
                self.log_signal.emit("--> Connection closed.")

    def execute_deployment(self):
        try:
            domain = self.credentials['domain']
            app_port = self.credentials['app_port']
            email = self.credentials['email']
            
            self.log_signal.emit("--> Uploading setup script to /tmp/setup_nginx.sh...")
            sftp = self.ssh.open_sftp()
            with sftp.file('/tmp/setup_nginx.sh', 'w') as f:
                f.write(SETUP_SCRIPT)
            sftp.chmod('/tmp/setup_nginx.sh', 0o755) # Make it executable
            sftp.close()
            self.log_signal.emit("--> Upload complete.")

            self.log_signal.emit("--> Executing script on server. This may take a few minutes...")
            command = f"sudo /tmp/setup_nginx.sh {domain} {app_port} {email}"
            stdin, stdout, stderr = self.ssh.exec_command(command, get_pty=True)

            # Real-time log streaming
            for line in iter(stdout.readline, ""):
                self.log_signal.emit(line.strip())
            
            exit_status = stdout.channel.recv_exit_status()
            
            # Check for errors in stderr
            error_output = stderr.read().decode('utf-8').strip()
            if error_output:
                 self.log_signal.emit(f"E:Errors:\n{error_output}")

            if exit_status == 0:
                self.finished_signal.emit(True, "Deployment script finished successfully.")
            else:
                self.finished_signal.emit(False, f"E:Deployment script failed with exit code {exit_status}.")

        except Exception as e:
            error_message = f"E:Script Execution Failed: {e}"
            self.log_signal.emit(error_message)
            self.finished_signal.emit(False, error_message)


class NginxDeployApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Nginx & SSL Deployment Tool")
        self.setGeometry(100, 100, 700, 600)

        # Central Widget and Layout
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.main_layout = QVBoxLayout(self.central_widget)

        # --- UI Elements ---
        self.create_credentials_box()
        self.create_domain_box()
        self.create_log_box()

        # Connect & Run Button
        self.run_button = QPushButton("Connect & Run Script")
        self.run_button.setStyleSheet("padding: 10px; font-size: 14px; font-weight: bold;")
        self.run_button.clicked.connect(self.start_deployment)
        self.main_layout.addWidget(self.run_button)

        # Status Bar
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Ready")

    def create_credentials_box(self):
        creds_box = QGroupBox("Server Credentials")
        creds_layout = QGridLayout()

        creds_layout.addWidget(QLabel("Host/IP:"), 0, 0)
        self.host_input = QLineEdit()
        self.host_input.setPlaceholderText("e.g., 192.168.1.100")
        creds_layout.addWidget(self.host_input, 0, 1)

        creds_layout.addWidget(QLabel("SSH Port:"), 0, 2)
        self.port_input = QLineEdit("22")
        creds_layout.addWidget(self.port_input, 0, 3)

        creds_layout.addWidget(QLabel("Username:"), 1, 0)
        self.user_input = QLineEdit()
        self.user_input.setPlaceholderText("e.g., root or ubuntu")
        creds_layout.addWidget(self.user_input, 1, 1, 1, 3)

        # Auth Method
        self.pass_radio = QRadioButton("Password:")
        self.pass_radio.setChecked(True)
        self.pass_radio.toggled.connect(self.toggle_auth_method)
        creds_layout.addWidget(self.pass_radio, 2, 0)
        
        self.pem_radio = QRadioButton("PEM Key Path:")
        creds_layout.addWidget(self.pem_radio, 3, 0)

        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.EchoMode.Password)
        creds_layout.addWidget(self.password_input, 2, 1, 1, 3)

        self.pem_input = QLineEdit()
        self.pem_input.setPlaceholderText("Click to browse for key.pem file")
        self.pem_input.setEnabled(False)
        creds_layout.addWidget(self.pem_input, 3, 1, 1, 2)
        
        self.browse_button = QPushButton("Browse...")
        self.browse_button.clicked.connect(self.browse_pem_file)
        self.browse_button.setEnabled(False)
        creds_layout.addWidget(self.browse_button, 3, 3)
        
        creds_box.setLayout(creds_layout)
        self.main_layout.addWidget(creds_box)

    def create_domain_box(self):
        domain_box = QGroupBox("Domain Setup")
        domain_layout = QGridLayout()

        domain_layout.addWidget(QLabel("Domain Name without https/www:"), 0, 0)
        self.domain_input = QLineEdit()
        self.domain_input.setPlaceholderText("e.g., example.com (without www)")
        domain_layout.addWidget(self.domain_input, 0, 1)

        domain_layout.addWidget(QLabel("Application Port:"), 1, 0)
        self.app_port_input = QLineEdit()
        self.app_port_input.setPlaceholderText("e.g., 3000, 8080")
        domain_layout.addWidget(self.app_port_input, 1, 1)
        
        domain_layout.addWidget(QLabel("Let's Encrypt Email:"), 2, 0)
        self.email_input = QLineEdit("dev@omega.ac")
        domain_layout.addWidget(self.email_input, 2, 1)

        domain_box.setLayout(domain_layout)
        self.main_layout.addWidget(domain_box)

    def create_log_box(self):
        log_box = QGroupBox("Logs & Output")
        log_layout = QVBoxLayout()
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setFontFamily("monospace")
        log_layout.addWidget(self.log_output)
        log_box.setLayout(log_layout)
        self.main_layout.addWidget(log_box)

    def toggle_auth_method(self):
        is_password = self.pass_radio.isChecked()
        self.password_input.setEnabled(is_password)
        self.pem_input.setEnabled(not is_password)
        self.browse_button.setEnabled(not is_password)

    def browse_pem_file(self):
        file_name, _ = QFileDialog.getOpenFileName(self, "Select PEM Key", "", "PEM Files (*.pem);;All Files (*)")
        if file_name:
            self.pem_input.setText(file_name)

    def start_deployment(self):
        credentials = {
            'host': self.host_input.text().strip(),
            'port': self.port_input.text().strip(),
            'user': self.user_input.text().strip(),
            'auth_method': 'password' if self.pass_radio.isChecked() else 'pem',
            'password': self.password_input.text(),
            'pem_path': self.pem_input.text().strip(),
            'domain': self.domain_input.text().strip(),
            'app_port': self.app_port_input.text().strip(),
            'email': self.email_input.text().strip()
        }

        # Basic Validation
        if not all([credentials['host'], credentials['port'], credentials['user'], credentials['domain'], credentials['app_port'], credentials['email']]):
            QMessageBox.warning(self, "Missing Information", "Please fill in all server and domain fields.")
            return

        self.log_output.clear()
        self.run_button.setEnabled(False)
        self.status_bar.showMessage("Deployment in progress...")

        # Run SSH tasks in a separate thread
        self.thread = QThread()
        self.worker = SSHWorker(credentials)
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.run)
        self.worker.finished_signal.connect(self.on_deployment_finish)
        self.worker.log_signal.connect(self.update_log)
        
        self.thread.start()

    def update_log(self, text):
        # Color coding for logs
        if text.startswith("E:"):
            self.log_output.append(f'<font color="red">{text}</font>')
        elif text.startswith("✅"):
             self.log_output.append(f'<font color="green"><b>{text}</b></font>')
        else:
            self.log_output.append(text)

    def on_deployment_finish(self, success, message):
        if success:
            self.status_bar.showMessage("Deployment finished successfully!")
            QMessageBox.information(self, "Success", "The deployment script completed successfully!")
        else:
            self.status_bar.showMessage("Deployment failed. Check logs for details.")
            QMessageBox.critical(self, "Failure", f"The deployment failed.\n\nDetails: {message}")
        
        self.run_button.setEnabled(True)
        self.thread.quit()
        self.thread.wait()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    main_win = NginxDeployApp()
    main_win.show()
    sys.exit(app.exec())
