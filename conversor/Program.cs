// Servicio interno que convierte planos entre DWG y DXF con ACadSharp (licencia MIT).
// Solo lo llama el backend: no se publica fuera de la red de Docker.
using ACadSharp;
using ACadSharp.IO;

const long TamanoMaximo = 100 * 1024 * 1024;

var builder = WebApplication.CreateBuilder(args);
builder.WebHost.ConfigureKestrel(o => o.Limits.MaxRequestBodySize = TamanoMaximo);
var app = builder.Build();

app.MapGet("/salud", () => Results.Ok(new { estado = "ok" }));

// DXF -> DWG en formato AutoCAD 2018, que abren AutoCAD 2018 y posteriores, salvo que se pida otro.
app.MapPost("/dwg", (HttpRequest peticion, string? version) => Convertir(peticion, entrada =>
{
    CadDocument doc = new DxfReader(entrada).Read();
    doc.Header.Version = version switch
    {
        "2000" => ACadVersion.AC1015,
        "2010" => ACadVersion.AC1024,
        "2013" => ACadVersion.AC1027,
        _ => ACadVersion.AC1032,
    };
    using var salida = new MemoryStream();
    using (var escritor = new DwgWriter(salida, doc)) escritor.Write();
    return salida.ToArray();
}));

app.MapPost("/dxf", (HttpRequest peticion) => Convertir(peticion, entrada =>
{
    CadDocument doc = new DwgReader(entrada).Read();
    using var salida = new MemoryStream();
    using (var escritor = new DxfWriter(salida, doc, false)) escritor.Write();
    return salida.ToArray();
}));

app.Run();

async Task<IResult> Convertir(HttpRequest peticion, Func<Stream, byte[]> conversion)
{
    using var entrada = new MemoryStream();
    await peticion.Body.CopyToAsync(entrada);
    entrada.Position = 0;
    try
    {
        return Results.Bytes(conversion(entrada), "application/octet-stream");
    }
    catch (Exception e)
    {
        app.Logger.LogWarning(e, "No se ha podido convertir el plano");
        return Results.Problem(detail: e.Message, statusCode: StatusCodes.Status422UnprocessableEntity);
    }
}
