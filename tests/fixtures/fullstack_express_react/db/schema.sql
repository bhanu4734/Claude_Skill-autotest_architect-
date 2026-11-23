CREATE TABLE customers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    tax_number VARCHAR(30) UNIQUE
);

CREATE TABLE invoices (
    id SERIAL PRIMARY KEY,
    number VARCHAR(20) NOT NULL UNIQUE,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    total NUMERIC(12, 2) NOT NULL CHECK (total > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'DRAFT',
    notes VARCHAR(500)
);
