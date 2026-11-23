export default function OrderForm() {
  return (
    <form action="/api/orders" method="post">
      <label htmlFor="sku">SKU</label>
      <input id="sku" name="sku" type="text" required maxLength={12} />
      <button type="submit">Place order</button>
    </form>
  );
}
