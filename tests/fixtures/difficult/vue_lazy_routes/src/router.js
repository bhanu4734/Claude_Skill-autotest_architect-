import { createRouter, createWebHistory } from 'vue-router';
import InvoiceDetail from './views/InvoiceDetail.vue';

const routes = [
  { path: '/invoices', component: () => import('./views/InvoiceList.vue') },
  { path: '/invoices/:id', component: InvoiceDetail },
];

export default createRouter({ history: createWebHistory(), routes });
