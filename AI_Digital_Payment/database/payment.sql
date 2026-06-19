CREATE DATABASE IF NOT EXISTS ai_digital_payment;
USE ai_digital_payment;

CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL UNIQUE,
    phone VARCHAR(20) NOT NULL,
    password VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS wallet (
    wallet_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    balance DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_wallet_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id INT AUTO_INCREMENT PRIMARY KEY,
    sender_id INT NULL,
    receiver_id INT NULL,
    amount DECIMAL(12,2) NOT NULL,
    transaction_type ENUM('ADD_MONEY', 'TRANSFER', 'BILL_PAYMENT') NOT NULL,
    category VARCHAR(80) DEFAULT 'General',
    transaction_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    status ENUM('SUCCESS', 'FAILED', 'PENDING') NOT NULL DEFAULT 'SUCCESS',
    fraud_status VARCHAR(40) NOT NULL DEFAULT 'Safe Transaction',
    device_type VARCHAR(40) DEFAULT 'Web',
    location VARCHAR(120) DEFAULT 'Unknown',
    notes VARCHAR(255),
    CONSTRAINT fk_transactions_sender FOREIGN KEY (sender_id) REFERENCES users(user_id) ON DELETE SET NULL,
    CONSTRAINT fk_transactions_receiver FOREIGN KEY (receiver_id) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS bills (
    bill_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    bill_type ENUM('Electricity', 'Water', 'Internet', 'Mobile Recharge') NOT NULL,
    amount DECIMAL(12,2) NOT NULL,
    status ENUM('PAID', 'FAILED', 'PENDING') NOT NULL DEFAULT 'PAID',
    paid_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_bills_user FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

CREATE INDEX idx_transactions_sender_time ON transactions(sender_id, transaction_time);
CREATE INDEX idx_transactions_receiver_time ON transactions(receiver_id, transaction_time);
CREATE INDEX idx_bills_user_time ON bills(user_id, paid_at);
