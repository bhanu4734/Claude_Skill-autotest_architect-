import { Component } from '@angular/core';
import { FormBuilder, Validators } from '@angular/forms';
import { HttpClient } from '@angular/common/http';

@Component({ selector: 'app-order-form', templateUrl: './order-form.component.html' })
export class OrderFormComponent {
  form = this.fb.group({
    reference: ['', [Validators.required, Validators.minLength(3), Validators.maxLength(40)]],
    quantity: [1, [Validators.required, Validators.min(1), Validators.max(500)]],
    notes: ['', [Validators.maxLength(200)]],
  });

  constructor(private fb: FormBuilder, private http: HttpClient) {}

  save() {
    return this.http.post(`${this.baseUrl}/orders`, this.form.value);
  }

  baseUrl = '/api/v1';
}
