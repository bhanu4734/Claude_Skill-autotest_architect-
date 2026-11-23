const express = require('express');
const invoiceRoutes = require('./routes/invoices');
const customerRoutes = require('./routes/customers');

const app = express();
app.use(express.json());
app.use('/api/invoices', invoiceRoutes);
app.use('/api/customers', customerRoutes);

app.listen(process.env.PORT || 4000);
module.exports = app;
