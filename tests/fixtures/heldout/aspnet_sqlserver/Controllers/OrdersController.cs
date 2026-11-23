using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using Orders.Dtos;

namespace Orders.Controllers;

[ApiController]
[Route("api/[controller]")]
public class OrdersController : ControllerBase
{
    [HttpGet]
    public IActionResult List() => Ok();

    [HttpGet("{id}")]
    public IActionResult Get(int id) => Ok();

    [HttpPost]
    [Authorize(Roles = "Clerk")]
    public IActionResult Create([FromBody] CreateOrderRequest request) => Created("", request);

    [HttpPost("{id}/cancel")]
    [Authorize]
    public IActionResult Cancel(int id) => Ok();
}
