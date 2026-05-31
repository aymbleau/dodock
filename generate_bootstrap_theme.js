const sass = require("sass");
const fs = require("fs");
const sass_options = require("./esbuild/sass_options");
let output_path = process.argv[2];
let scss_content = process.argv[3];
scss_content = scss_content.replace(/\\n/g, "\n");

sass.render(
	{
		data: scss_content,
		outputStyle: "compressed",
		// Silence Sass deprecation warnings (e.g. legacy-js-api, @import).
		// They are written to stderr and would otherwise be treated as a
		// compilation failure by the Python caller. Real errors still surface
		// through the `err` callback below.
		logger: sass.Logger.silent,
		...sass_options,
	},
	function (err, result) {
		if (err) {
			console.error(err.formatted);
			return;
		}

		fs.writeFile(output_path, result.css, function (err) {
			if (!err) {
				console.log(output_path);
			} else {
				console.error(err);
			}
		});
	}
);
