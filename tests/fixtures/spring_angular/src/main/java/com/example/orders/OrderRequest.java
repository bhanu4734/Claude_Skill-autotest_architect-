package com.example.orders;

import javax.validation.constraints.*;

public class OrderRequest {

    @NotNull
    @Size(min = 3, max = 40)
    private String reference;

    @NotNull
    @Min(1)
    @Max(500)
    private Integer quantity;

    @Email
    private String contactEmail;

    @Size(max = 200)
    private String notes;
}
