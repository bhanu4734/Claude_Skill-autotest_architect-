package com.example.shop;

import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping(
    value = "/api/shop/carts",
    produces = "application/json"
)
public class CartController {

    @GetMapping(
        value = "/{cartId}",
        produces = "application/json")
    public Cart get(@PathVariable String cartId) {
        return null;
    }

    @RequestMapping(path = "/{cartId}/items", method = RequestMethod.POST)
    @PreAuthorize("hasRole('CUSTOMER')")
    public void addItem(@PathVariable String cartId) {
    }
}
