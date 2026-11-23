namespace Orders.Services;

public class OrderService
{
    public void ValidateOrderTotal(decimal total)
    {
        if (total <= 0)
        {
            throw new ArgumentException("Order total must be positive");
        }
    }
}
