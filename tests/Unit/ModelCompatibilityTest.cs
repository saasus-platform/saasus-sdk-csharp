using System.Collections;
using System.Reflection;
using authapi.Model;
using Newtonsoft.Json.Linq;
using pricingapi.Model;
using Xunit;

namespace SaasusSdk.Unit;

public class ModelCompatibilityTest
{
    [Fact]
    public void V1_13_18ConstructorSignaturesRemainAvailable()
    {
        RequireConstructor(
            typeof(BasicInfo),
            typeof(string),
            typeof(bool),
            typeof(DnsRecord),
            typeof(DnsRecord),
            typeof(List<DnsRecord>),
            typeof(string),
            typeof(string),
            typeof(string),
            typeof(bool));
        RequireConstructor(typeof(MessageTemplate), typeof(string), typeof(string));
        RequireConstructor(
            typeof(SignInSettings),
            typeof(PasswordPolicy),
            typeof(DeviceConfiguration),
            typeof(MfaConfiguration),
            typeof(RecaptchaProps),
            typeof(AccountVerification),
            typeof(SelfRegist),
            typeof(IdentityProviderConfiguration),
            typeof(RefreshTokenValidity));
        RequireConstructor(
            typeof(UpdateSignInSettingsParam),
            typeof(PasswordPolicy),
            typeof(DeviceConfiguration),
            typeof(MfaConfiguration),
            typeof(RecaptchaProps),
            typeof(AccountVerification),
            typeof(SelfRegist),
            typeof(RefreshTokenValidity));
        RequireConstructor(
            typeof(PricingPlan),
            typeof(string),
            typeof(string),
            typeof(string),
            typeof(bool),
            typeof(List<PricingMenu>),
            typeof(string));
        RequireConstructor(
            typeof(PricingPlanProps),
            typeof(List<PricingMenu>),
            typeof(string),
            typeof(string),
            typeof(string),
            typeof(bool));
        RequireConstructor(
            typeof(SavePricingPlanParam),
            typeof(string),
            typeof(string),
            typeof(string),
            typeof(List<string>));
    }

    [Fact]
    public void LegacyBasicInfoConstructorLeavesAddedPropertiesUnspecified()
    {
        var instance = RequireConstructor(
                typeof(BasicInfo),
                typeof(string),
                typeof(bool),
                typeof(DnsRecord),
                typeof(DnsRecord),
                typeof(List<DnsRecord>),
                typeof(string),
                typeof(string),
                typeof(string),
                typeof(bool))
            .Invoke(new object?[]
            {
                "example.com",
                false,
                new DnsRecord(DnsRecord.TypeEnum.CNAME, "name", "value"),
                new DnsRecord(DnsRecord.TypeEnum.CNAME, "name", "value"),
                new List<DnsRecord>(),
                "default.example.com",
                "from@example.com",
                "reply@example.com",
                false,
            });

        AssertPropertyIsNullWhenPresent(instance, "DomainSetupStatus");
        AssertPropertyIsNullWhenPresent(instance, "DomainSetupReasonCode");
    }

    [Fact]
    public void LegacyMessageTemplateConstructorLeavesHtmlMessageUnspecified()
    {
        var instance = RequireConstructor(typeof(MessageTemplate), typeof(string), typeof(string))
            .Invoke(new object?[] { "subject", "message" });

        AssertPropertyIsNullWhenPresent(instance, "HtmlMessage");
    }

    [Fact]
    public void LegacySignInSettingsConstructorRepresentsUnconfiguredPkce()
    {
        var instance = RequireConstructor(
                typeof(SignInSettings),
                typeof(PasswordPolicy),
                typeof(DeviceConfiguration),
                typeof(MfaConfiguration),
                typeof(RecaptchaProps),
                typeof(AccountVerification),
                typeof(SelfRegist),
                typeof(IdentityProviderConfiguration),
                typeof(RefreshTokenValidity))
            .Invoke(new object?[]
            {
                new PasswordPolicy(),
                new DeviceConfiguration(),
                new MfaConfiguration(),
                new RecaptchaProps("site-key", "secret-key"),
                new AccountVerification(),
                new SelfRegist(),
                new IdentityProviderConfiguration("example.com", "https://example.com/redirect", "entity", "https://example.com/reply"),
                new RefreshTokenValidity(),
            });

        var property = instance.GetType().GetProperty("PkceSettings");
        if (property == null)
        {
            return;
        }
        var pkceSettings = property.GetValue(instance);
        Assert.NotNull(pkceSettings);
        Assert.Equal(false, pkceSettings!.GetType().GetProperty("PkceRequired")?.GetValue(pkceSettings));
        Assert.Equal("", pkceSettings.GetType().GetProperty("PkceStartUrl")?.GetValue(pkceSettings));
    }

    [Fact]
    public void LegacyUpdateSignInSettingsParamConstructorOmitsPkceSettings()
    {
        var instance = RequireConstructor(
                typeof(UpdateSignInSettingsParam),
                typeof(PasswordPolicy),
                typeof(DeviceConfiguration),
                typeof(MfaConfiguration),
                typeof(RecaptchaProps),
                typeof(AccountVerification),
                typeof(SelfRegist),
                typeof(RefreshTokenValidity))
            .Invoke(new object?[] { null, null, null, null, null, null, null });

        AssertPropertyIsNullWhenPresent(instance, "PkceSettings");
    }

    [Fact]
    public void LegacyPricingPlanConstructorsRepresentMissingLimitsAsEmptyLists()
    {
        var plan = RequireConstructor(
                typeof(PricingPlan),
                typeof(string),
                typeof(string),
                typeof(string),
                typeof(bool),
                typeof(List<PricingMenu>),
                typeof(string))
            .Invoke(new object?[]
            {
                "plan",
                "Plan",
                "description",
                true,
                new List<PricingMenu>(),
                "plan-id",
            });
        var props = RequireConstructor(
                typeof(PricingPlanProps),
                typeof(List<PricingMenu>),
                typeof(string),
                typeof(string),
                typeof(string),
                typeof(bool))
            .Invoke(new object?[]
            {
                new List<PricingMenu>(),
                "plan",
                "Plan",
                "description",
                true,
            });

        AssertListPropertyIsEmptyWhenPresent(plan, "MeteringUnitLimits");
        AssertListPropertyIsEmptyWhenPresent(props, "MeteringUnitLimits");
    }

    [Fact]
    public void LegacySavePricingPlanParamCanDistinguishOmittedEmptyAndPresentLimits()
    {
        var instance = RequireConstructor(
                typeof(SavePricingPlanParam),
                typeof(string),
                typeof(string),
                typeof(string),
                typeof(List<string>))
            .Invoke(new object?[] { "plan", "Plan", "description", new List<string>() });
        var property = instance.GetType().GetProperty("MeteringUnitLimits");
        if (property == null)
        {
            return;
        }

        Assert.Null(property.GetValue(instance));
        Assert.False(JObject.FromObject(instance).ContainsKey("metering_unit_limits"));

        var limitType = instance.GetType().Assembly.GetType("pricingapi.Model.MeteringUnitLimit");
        Assert.NotNull(limitType);
        var listType = typeof(List<>).MakeGenericType(limitType!);
        var limits = (IList)Activator.CreateInstance(listType)!;
        property.SetValue(instance, limits);
        var emptyJson = JObject.FromObject(instance);
        Assert.True(emptyJson.ContainsKey("metering_unit_limits"));
        Assert.Empty(emptyJson["metering_unit_limits"]!);

        var limit = Activator.CreateInstance(limitType!, nonPublic: true)!;
        limitType!.GetProperty("MeteringUnitName")?.SetValue(limit, "unit");
        limitType.GetProperty("UpperCount")?.SetValue(limit, 100L);
        limits.Add(limit);
        var populatedJson = JObject.FromObject(instance);
        var serializedLimit = Assert.Single(populatedJson["metering_unit_limits"]!);
        Assert.Equal("unit", serializedLimit["metering_unit_name"]);
        Assert.Equal(100, serializedLimit["upper_count"]);
    }

    private static ConstructorInfo RequireConstructor(Type type, params Type[] parameterTypes)
    {
        var constructor = type.GetConstructor(parameterTypes);
        Assert.NotNull(constructor);
        return constructor!;
    }

    private static void AssertPropertyIsNullWhenPresent(object instance, string propertyName)
    {
        var property = instance.GetType().GetProperty(propertyName);
        if (property != null)
        {
            Assert.Null(property.GetValue(instance));
        }
    }

    private static void AssertListPropertyIsEmptyWhenPresent(object instance, string propertyName)
    {
        var property = instance.GetType().GetProperty(propertyName);
        if (property == null)
        {
            return;
        }
        var value = Assert.IsAssignableFrom<IEnumerable>(property.GetValue(instance));
        Assert.Empty(value);
    }
}
