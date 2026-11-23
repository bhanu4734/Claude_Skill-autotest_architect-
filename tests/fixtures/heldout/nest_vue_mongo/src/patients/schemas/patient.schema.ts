import * as mongoose from 'mongoose';

export const PatientSchema = new mongoose.Schema({
  name: { type: String, required: true, maxlength: 80 },
  email: { type: String, unique: true },
  age: Number,
  status: { type: String, enum: ['ACTIVE', 'DISCHARGED'] },
});
