if (args is ["--health-check"])
{
    using var client = new HttpClient(new HttpClientHandler { UseProxy = false })
        { Timeout = TimeSpan.FromSeconds(3) };
    using var response = await client.GetAsync("http://127.0.0.1:8080/healthz");
    response.EnsureSuccessStatusCode();
    return;
}

var app = WebApplication.CreateBuilder(args).Build();
var catalog = new Dictionary<int, Product>
{
    [1] = new(1, "USB hub", 1299),
    [2] = new(2, "Laptop stand", 2450)
};

app.MapGet("/healthz", () => Results.Ok());
app.MapGet("/products/{id:int}", (int id) =>
    catalog.TryGetValue(id, out var product) ? Results.Ok(product) : Results.NotFound());

app.Run();

record Product(int Id, string Name, int UnitPriceCents);
