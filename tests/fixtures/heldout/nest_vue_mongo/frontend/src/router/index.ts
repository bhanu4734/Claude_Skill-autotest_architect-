import { createRouter, createWebHistory } from 'vue-router';

const routes = [
  { path: '/patients', component: () => import('../views/PatientList.vue') },
  { path: '/patients/new', component: () => import('../views/PatientForm.vue') },
];

export default createRouter({ history: createWebHistory(), routes });
