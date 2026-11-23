import { Component } from '@angular/core';
import { HttpClient } from '@angular/common/http';

@Component({ selector: 'app-orders-list', templateUrl: './orders-list.component.html' })
export class OrdersListComponent {
  constructor(private http: HttpClient) {}

  load() {
    return this.http.get('/api/v1/orders');
  }
}
