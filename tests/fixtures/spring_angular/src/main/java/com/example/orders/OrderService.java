package com.example.orders;

import org.springframework.stereotype.Service;

@Service
public class OrderService {

    private final OrderRepository orderRepository;

    public OrderService(OrderRepository orderRepository) {
        this.orderRepository = orderRepository;
    }

    public Object findAll() { return orderRepository.findAll(); }

    public Object find(Long id) { return orderRepository.findById(id); }

    public Object create(OrderRequest request) {
        if (request.getQuantity() > 500) {
            throw new IllegalArgumentException("Quantity exceeds the maximum allowed per order");
        }
        return orderRepository.save(null);
    }

    public Object approve(Long id) {
        return null;
    }
}
