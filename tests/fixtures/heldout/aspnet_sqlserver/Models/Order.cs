using System.ComponentModel.DataAnnotations;

namespace Orders.Models;

public class Order
{
    [Key]
    public int Id { get; set; }

    [Required]
    [MaxLength(20)]
    public string OrderNumber { get; set; } = "";

    public decimal Total { get; set; }

    public OrderStatus Status { get; set; }
}
