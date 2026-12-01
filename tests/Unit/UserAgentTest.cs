using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Xml.Linq;
using authapi.Api;
using authapi.Client;
using Xunit;

namespace SaasusSdk.Unit;

// Environment variables are process-wide, so the tests in this class run serially.
public class UserAgentTest : IDisposable
{
    private static readonly string Product = "SaaSus-SDK-csharp/" + ReadPackageVersion();
    private static readonly string GeneratedDefault = new Configuration().UserAgent;

    private readonly HttpListener _listener = new();
    private readonly string _baseUrl;
    private readonly Dictionary<string, string?> _savedEnvironment = new();

    public UserAgentTest()
    {
        foreach (var (name, value) in new[]
                 {
                     ("SAASUS_SAAS_ID", "test-saas"),
                     ("SAASUS_API_KEY", "test-key"),
                     ("SAASUS_SECRET_KEY", "test-secret"),
                 })
        {
            _savedEnvironment[name] = Environment.GetEnvironmentVariable(name);
            Environment.SetEnvironmentVariable(name, value);
        }

        _baseUrl = $"http://127.0.0.1:{FreePort()}/v1/auth";
        _listener.Prefixes.Add(_baseUrl + "/");
        _listener.Start();
    }

    public void Dispose()
    {
        _listener.Close();
        foreach (var (name, value) in _savedEnvironment)
        {
            Environment.SetEnvironmentVariable(name, value);
        }
    }

    [Fact]
    public void GeneratedDefaultHasNoSdkIdentifier()
    {
        Assert.DoesNotContain("SaaSus-SDK-csharp/", GeneratedDefault);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task AppendsSdkIdentifierToGeneratedDefault(bool async)
    {
        var userAgent = await SendGetAuthInfo(new Configuration { BasePath = _baseUrl }, async);

        Assert.Equal($"{GeneratedDefault} {Product}", userAgent);
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task PreservesConfiguredUserAgent(bool async)
    {
        var configuration = new Configuration { BasePath = _baseUrl, UserAgent = "MyApp/1.0" };

        Assert.Equal($"MyApp/1.0 {Product}", await SendGetAuthInfo(configuration, async));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task PreservesDefaultHeaderUserAgentAndAddsIdentifierOnce(bool async)
    {
        var configuration = new Configuration
        {
            BasePath = _baseUrl,
            DefaultHeaders = new Dictionary<string, string> { ["user-agent"] = $"MyApp/1.0 {Product}" },
        };

        Assert.Equal($"MyApp/1.0 {Product}", await SendGetAuthInfo(configuration, async));
    }

    private async Task<string> SendGetAuthInfo(Configuration configuration, bool async)
    {
        var received = Task.Run(async () =>
        {
            var context = await _listener.GetContextAsync();
            var authorization = context.Request.Headers["Authorization"] ?? "";
            var userAgents = context.Request.Headers.GetValues("User-Agent") ?? Array.Empty<string>();
            var body = Encoding.UTF8.GetBytes("{\"callback_url\":\"https://example.test/callback\"}");
            context.Response.ContentType = "application/json";
            context.Response.OutputStream.Write(body);
            context.Response.Close();
            return (authorization, userAgents);
        });

        var api = new AuthInfoApi(configuration);
        if (async)
        {
            await api.GetAuthInfoAsync();
        }
        else
        {
            api.GetAuthInfo();
        }

        var (sentAuthorization, sentUserAgents) = await received.WaitAsync(TimeSpan.FromSeconds(10));
        Assert.StartsWith("SAASUSSIGV1 ", sentAuthorization);
        return Assert.Single(sentUserAgents);
    }

    private static int FreePort()
    {
        var socket = new TcpListener(IPAddress.Loopback, 0);
        socket.Start();
        var port = ((IPEndPoint)socket.LocalEndpoint).Port;
        socket.Stop();
        return port;
    }

    // The package version in the .csproj is what update-version.sh keeps in sync with SdkVersion.cs.
    private static string ReadPackageVersion()
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        while (directory != null && !File.Exists(Path.Combine(directory.FullName, "saasus-sdk-csharp.csproj")))
        {
            directory = directory.Parent;
        }
        if (directory == null)
        {
            throw new InvalidOperationException("saasus-sdk-csharp.csproj not found");
        }
        var project = XDocument.Load(Path.Combine(directory.FullName, "saasus-sdk-csharp.csproj"));
        return project.Descendants("Version").Single().Value;
    }
}
