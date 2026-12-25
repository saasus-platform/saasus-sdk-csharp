import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[2] / "tools" / "preserve_model_constructors.py"
spec = importlib.util.spec_from_file_location("preserve_model_constructors", MODULE_PATH)
preserve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preserve)


def rule(name, property_name, replacement=None):
    return preserve.ParameterRule(name, property_name, replacement, "test")


class PreserveModelConstructorsTest(unittest.TestCase):
    def test_removes_optional_parameter_and_preserves_generic_parameters(self):
        source = """namespace testapi.Model
{
    public partial class Example
    {
        /// <summary>
        /// Initializes a new instance of the <see cref=\"Example\" /> class.
        /// </summary>
        /// <param name=\"attributes\">Attributes.</param>
        /// <param name=\"subject\">Subject.</param>
        /// <param name=\"htmlMessage\">HTML message.</param>
        public Example(Dictionary<string, Object> attributes = default(Dictionary<string, Object>), string subject = default(string), string htmlMessage = default(string))
        {
            this.Attributes = attributes;
            this.Subject = subject;
            this.HtmlMessage = htmlMessage;
        }
    }
}
"""

        transformed, removed, skipped = preserve.transform_model(
            source, "Example", [rule("htmlMessage", "HtmlMessage")]
        )

        self.assertEqual(["htmlMessage"], removed)
        self.assertEqual([], skipped)
        self.assertIn(
            "public Example(Dictionary<string, Object> attributes = default(Dictionary<string, Object>), string subject = default(string))",
            transformed,
        )
        self.assertNotIn('<param name="htmlMessage">', transformed)
        self.assertNotIn("this.HtmlMessage = htmlMessage;", transformed)
        self.assertIn("this.Attributes = attributes;", transformed)
        self.assertIn("this.Subject = subject;", transformed)

    def test_removes_required_parameter_validation_and_applies_replacement(self):
        source = """namespace testapi.Model
{
    public partial class Plan
    {
        /// <param name=\"name\">Name.</param>
        /// <param name=\"meteringUnitLimits\">Limits.</param>
        /// <param name=\"id\">Id.</param>
        public Plan(string name = default(string), List<MeteringUnitLimit> meteringUnitLimits = default(List<MeteringUnitLimit>), string id = default(string))
        {
            // to ensure \"name\" is required (not null)
            if (name == null)
            {
                throw new ArgumentNullException(\"name is a required property for Plan and cannot be null\");
            }
            this.Name = name;
            // to ensure \"meteringUnitLimits\" is required (not null)
            if (meteringUnitLimits == null)
            {
                throw new ArgumentNullException(\"meteringUnitLimits is a required property for Plan and cannot be null\");
            }
            this.MeteringUnitLimits = meteringUnitLimits;
            this.Id = id;
        }
    }
}
"""

        transformed, removed, skipped = preserve.transform_model(
            source,
            "Plan",
            [rule("meteringUnitLimits", "MeteringUnitLimits", "new List<MeteringUnitLimit>()")],
        )

        self.assertEqual(["meteringUnitLimits"], removed)
        self.assertEqual([], skipped)
        self.assertIn(
            "public Plan(string name = default(string), string id = default(string))",
            transformed,
        )
        self.assertNotIn('// to ensure "meteringUnitLimits" is required', transformed)
        self.assertIn("this.MeteringUnitLimits = new List<MeteringUnitLimit>();", transformed)
        self.assertNotIn("meteringUnitLimits == null", transformed)

    def test_missing_parameter_leaves_source_unchanged(self):
        source = """public class Example
{
    public Example(string subject = default(string))
    {
        this.Subject = subject;
    }
}
"""

        transformed, removed, skipped = preserve.transform_model(
            source, "Example", [rule("htmlMessage", "HtmlMessage")]
        )

        self.assertEqual(source, transformed)
        self.assertEqual([], removed)
        self.assertEqual(["htmlMessage"], skipped)

    def test_comma_inside_string_default_does_not_split_parameter(self):
        parts = preserve.split_top_level_commas(
            'string label = @"a,b", List<Dictionary<string, Object>> values = default(List<Dictionary<string, Object>>), int count = default(int)'
        )

        self.assertEqual(3, len(parts))
        self.assertEqual("label", preserve.parameter_name(parts[0]))
        self.assertEqual("values", preserve.parameter_name(parts[1]))
        self.assertEqual("count", preserve.parameter_name(parts[2]))

    def test_missing_assignment_fails_instead_of_leaving_partly_transformed_output(self):
        source = """public class Example
{
    public Example(string subject = default(string), string htmlMessage = default(string))
    {
        this.Subject = subject;
    }
}
"""

        with self.assertRaises(preserve.TransformError):
            preserve.transform_model(source, "Example", [rule("htmlMessage", "HtmlMessage")])

    def test_removes_multiple_parameters_from_one_constructor(self):
        source = """public class Example
{
    /// <param name="subject">Subject.</param>
    /// <param name="firstAdded">First.</param>
    /// <param name="secondAdded">Second.</param>
    public Example(string subject = default(string), string firstAdded = default(string), string secondAdded = default(string))
    {
        this.Subject = subject;
        this.FirstAdded = firstAdded;
        this.SecondAdded = secondAdded;
    }
}
"""

        transformed, removed, skipped = preserve.transform_model(
            source,
            "Example",
            [rule("firstAdded", "FirstAdded"), rule("secondAdded", "SecondAdded")],
        )

        self.assertEqual(["firstAdded", "secondAdded"], removed)
        self.assertEqual([], skipped)
        self.assertIn("public Example(string subject = default(string))", transformed)
        self.assertNotIn("firstAdded", transformed)
        self.assertNotIn("secondAdded", transformed)
        self.assertIn("this.Subject = subject;", transformed)

    def test_manifest_is_valid_and_covers_the_agreed_models(self):
        root = Path(__file__).resolve().parents[2]
        models = preserve.load_manifest(root / "compatibility" / "model-constructors.json")
        by_file = {model.file: model for model in models}

        self.assertEqual(7, len(models))
        for file in [
            "generated/authapi/Model/BasicInfo.cs",
            "generated/authapi/Model/MessageTemplate.cs",
            "generated/authapi/Model/SignInSettings.cs",
            "generated/authapi/Model/UpdateSignInSettingsParam.cs",
            "generated/pricingapi/Model/PricingPlan.cs",
            "generated/pricingapi/Model/PricingPlanProps.cs",
            "generated/pricingapi/Model/SavePricingPlanParam.cs",
        ]:
            self.assertIn(file, by_file)

        replacements = {
            parameter.name: parameter.replacement
            for model in models
            for parameter in model.parameters
            if parameter.replacement is not None
        }
        self.assertEqual('new PkceSettings(false, "")', replacements["pkceSettings"])
        self.assertEqual("new List<MeteringUnitLimit>()", replacements["meteringUnitLimits"])

    def test_manifest_rejects_files_outside_generated(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "model-constructors.json"
            manifest.write_text(json.dumps({
                "version": 1,
                "models": [{
                    "file": "../outside.cs",
                    "class": "Example",
                    "parameters": [{"name": "added", "property": "Added"}],
                }],
            }), encoding="utf-8")

            with self.assertRaises(preserve.TransformError):
                preserve.load_manifest(manifest)

if __name__ == "__main__":
    unittest.main()
