using System.ComponentModel.DataAnnotations;

namespace Orders.Models;

public class Product
{
    [Key]
    public int Id { get; set; }

    [Required]
    [MaxLength(40)]
    public string Sku { get; set; } = "";

    public string Name { get; set; } = "";
}
