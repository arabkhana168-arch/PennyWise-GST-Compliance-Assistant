# PennyWise -- AI-Powered GST Compliance Assistant 🇮🇳

**Simplifying GST Compliance. Protecting Business Finances.**

PennyWise is an AI-powered GST compliance assistant designed to help
small businesses in India understand GST-related information, review
invoice discrepancies, and handle consignment-related queries.

The project uses **IBM watsonx Orchestrate** to power its AI assistant
and a web interface built with **HTML, CSS, JavaScript, and Python
Flask**.

## 🚀 Key Features

### 1. GST Information Assistant

-   Answers GST-related questions in a conversational format.
-   Helps users understand GST rules and compliance topics.
-   Uses a knowledge base to support relevant answers.

### 2. Invoice Reconciliation

-   Helps compare invoice information.
-   Identifies discrepancies and exceptions.
-   Highlights potential financial and Input Tax Credit (ITC) risks.
-   Presents reconciliation findings in a clear, understandable format.

### 3. Consignment-Related Assistance

-   Answers consignment-related compliance questions.
-   Helps users understand relevant e-Way Bill information and
    requirements.

## 🧠 AI Platform

PennyWise uses **IBM watsonx Orchestrate** to deploy and run its AI
agent. The agent is connected to the web application through an API
integration.

## 🛠️ Technology Stack

  Technology                Purpose
  ------------------------- --------------------------------
  Python                    Backend logic and integrations
  Flask                     Web application backend
  HTML5                     Frontend structure
  CSS3                      Interface styling
  JavaScript                Frontend interactions
  IBM watsonx Orchestrate   AI agent orchestration
  IBM Cloud                 Cloud deployment

## 🏗️ High-Level Architecture

``` text
                 USER
                   |
                   v
          HTML / CSS / JavaScript
                   |
                   v
              FLASK BACKEND
                   |
                   v
        IBM watsonx Orchestrate API
                   |
                   v
             PENNYWISE AGENT
                   |
          +--------+--------+
          |        |        |
          v        v        v
       GST Info  Invoice  Consignment
                 Reconciliation Queries
                   |
                   v
             AI RESPONSE
                   |
                   v
                  USER
```

## 📁 Project Structure

A typical project structure may look like this. Adjust it to match your
actual files and folders.

``` text
PennyWise/
├── app.py
├── requirements.txt
├── .env
├── .gitignore
├── templates/
│   └── index.html
└── static/
    ├── css/
    ├── js/
    └── images/
```

## ⚙️ Run Locally

### 1. Clone the repository

``` bash
git clone https://github.com/YOUR-USERNAME/PennyWise.git
cd PennyWise
```

### 2. Create and activate a virtual environment

``` bash
python -m venv .venv
```

**Windows:**

``` bash
.venv\Scripts\activate
```

### 3. Install dependencies

``` bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root and add the configuration
required by your application.

For example:

``` env
WXO_URL=your_watsonx_orchestrate_url
WXO_API_KEY=your_api_key
WXO_AGENT_ID=your_agent_id
```

Use the exact variable names expected by your Flask application. Replace
the placeholders with your own values.

### 5. Start the application

``` bash
python app.py
```

Open the local address shown in your terminal. For a typical Flask
development server, this is:

``` text
http://127.0.0.1:5000
```

## 🔐 Security

-   Keep API keys and credentials in environment variables.
-   Never commit `.env` files or secret credentials to GitHub.
-   Add `.env` and your virtual environment folder to `.gitignore`.
-   Do not expose private API keys in screenshots, source code, or
    public documentation.

Example `.gitignore`:

``` gitignore
.env
.venv/
__pycache__/
*.py[cod]
.DS_Store
```

## 🎯 Project Objective

The goal of PennyWise is to make GST-related assistance more accessible
to small businesses by combining AI-powered information support, invoice
reconciliation assistance, and consignment-related guidance in one
place.

## 🔮 Future Improvements

-   Enhanced invoice document processing.
-   More GST compliance workflows.
-   Improved reports and analytics.
-   Additional business integrations.

## 👨‍💻 Project Information

-   **Project:** PennyWise
-   **Category:** AI / FinTech / GST Compliance
-   **AI Platform:** IBM watsonx Orchestrate
-   **Cloud Platform:** IBM Cloud

------------------------------------------------------------------------

**PennyWise -- Making GST Compliance Smarter and Simpler.**
