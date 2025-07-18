# Nginx & SSL Deployment Tool

A user-friendly desktop application built with Python and PyQt6 to automate the setup of an Nginx reverse proxy with a free Let's Encrypt SSL certificate on a remote server.

*(Add a screenshot of your application here)*

## Description

This tool provides a simple graphical user interface (GUI) to securely connect to a remote Debian/Ubuntu server via SSH (using either a password or a PEM key). It then executes a script to:

1. Install Nginx, Certbot, and other required packages.
2. Configure Nginx as a reverse proxy to your web application.
3. Obtain and install a free SSL certificate from Let's Encrypt for your domain.
4. Display the entire process log in real-time within the app.

It eliminates the need for manual SSH sessions and complex command-line operations, making server setup quick and repeatable.

## Features

* **Graphical User Interface:** Easy-to-use interface built with PyQt6.
* **Secure SSH Connection:** Supports both password and PEM key authentication.
* **Automated Deployment:** Fully automates Nginx and SSL setup with a single click.
* **Real-time Logging:** View server-side logs directly in the application window.
* **Error Highlighting:** Logs are color-coded to easily spot errors.
* **No "www" Subdomain:** Configures SSL for the exact domain you provide.

## Requirements

* Python 3.6+
* A target server running a Debian-based OS (like Ubuntu).
* A domain name pointed to your server's IP address.

## Setup and Installation

Follow these steps to set up and run the application on your local machine.

**1. Clone the Repository**

```

git clone [https://github.com/iamtakdir/automated-tool-nginx-ssl.git](https://www.google.com/search?q=https://github.com/iamtakdir/automated-tool-nginx-ssl.git)
cd automated-tool-nginx-ssl

```

**2. Create and Activate a Python Virtual Environment**

It is highly recommended to use a virtual environment to manage project dependencies.

* **On macOS/Linux:**

```

python3 -m venv venv
source venv/bin/activate

```

* **On Windows:**

```

python -m venv venv
.\\venv\\Scripts\\activate

```

Your terminal prompt should now be prefixed with `(venv)`.

**3. Install Dependencies**

Install the required Python packages using pip.

```

pip install PyQt6 paramiko

```

## How to Use

1. **Run the Application:**

```

python nginx\_deploy\_app.py

```

2. **Enter Server Credentials:**

* **Host/IP:** Your server's IP address or hostname.
* **SSH Port:** The SSH port (usually 22).
* **Username:** The user to log in as (e.g., `root`, `ubuntu`).
* **Authentication Method:**
  * Select **Password** and enter the user's password.
  * Select **PEM Key Path**, click "Browse...", and select your `.pem` private key file.

3. **Enter Domain Information:**

* **Domain Name:** Your domain (e.g., `example.com`, without `www`).
* **Application Port:** The port your application is running on inside the server (e.g., `3000`, `8080`).
* **Let's Encrypt Email:** The email for SSL certificate registration and renewal notices.

4. **Run the Script:**

* Click the **"Connect & Run Script"** button.
* The application will connect to the server and execute the setup.
* Watch the logs appear in the "Logs & Output" text area.
* You will be notified upon success or failure.

## Author

This project was created by *@iamtakdir*

```
