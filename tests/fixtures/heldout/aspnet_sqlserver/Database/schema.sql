CREATE TABLE Orders (
    Id INT PRIMARY KEY,
    OrderNumber NVARCHAR(20) NOT NULL UNIQUE,
    Total DECIMAL(12, 2) NOT NULL,
    Status NVARCHAR(20) NOT NULL CHECK (Status IN ('Draft', 'Submitted', 'Shipped', 'Cancelled'))
);
