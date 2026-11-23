import axios from 'axios';

export const listPatients = () => axios.get('/api/patients');
export const createPatient = (body: unknown) => axios.post('/api/patients', body);
export const deletePatient = (id: string) => axios.delete(`/api/patients/${id}`);
