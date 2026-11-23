using System.ComponentModel.DataAnnotations;

namespace Orders.Dtos;

public class CreateOrderRequest
{
    [Required]
    [MaxLength(20)]
    public string OrderNumber { get; set; } = "";

    [StringLength(100, MinimumLength = 2)]
    public string CustomerName { get; set; } = "";
}
