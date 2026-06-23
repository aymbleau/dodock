import click

from frappe.commands import get_site, pass_context
from frappe.exceptions import SiteNotSpecifiedError
from frappe.utils.bench_helper import CliCtxObj

APP_MAPPING = {"dokos": "erpnext", "dodock": "frappe"}


# translation
@click.command("build-message-files")
@pass_context
def build_message_files(context: CliCtxObj):
	"Build message files for translation"
	import frappe.translate

	for site in context.sites:
		try:
			frappe.init(site)
			frappe.connect()
			frappe.translate.rebuild_all_translation_files()
		finally:
			frappe.destroy()
	if not context.sites:
		raise SiteNotSpecifiedError


@click.command("new-language")  # , help="Create lang-code.csv for given app")
@click.argument("lang_code")  # , help="Language code eg. en")
@click.argument("app")  # , help="App name eg. frappe")
@pass_context
def new_language(context: CliCtxObj, lang_code, app):
	"""Create lang-code.csv for given app"""
	import frappe.translate

	if not context.sites:
		raise Exception("--site is required")

	# init site
	frappe.init(site=context.sites[0])
	frappe.connect()
	translations = frappe.translate.get_untranslated(
		lang_code, get_all=all, app=APP_MAPPING.get(app, app), write=False
	)
	frappe.translate.write_translations_file(APP_MAPPING.get(app, app), lang_code, translations)

	app = APP_MAPPING.get(app, app)
	print(f"File created at ./apps/{app}/{app}/translations/{lang_code}.csv")
	print("You will need to add the language in frappe/geo/languages.csv, if you haven't done it already.")


@click.command("get-untranslated")
@click.argument("lang")
@click.argument(
	"untranslated_file",
	type=click.Path(dir_okay=False, file_okay=True, resolve_path=True),
)
@click.option("--all", default=False, is_flag=True, help="Get all message strings")
@click.option("--app", default=None, help="Selected application")
@pass_context
def get_untranslated(context: CliCtxObj, lang, untranslated_file, app="_ALL_APPS", all=None):
	"Get untranslated strings for language"
	import frappe.translate

	site = get_site(context)
	try:
		frappe.init(site)
		frappe.connect()
		frappe.translate.get_untranslated(lang, untranslated_file, get_all=all, app=APP_MAPPING.get(app, app))
	finally:
		frappe.destroy()


@click.command("update-translations")
@click.argument("lang")
@click.argument(
	"untranslated_file",
	type=click.Path(exists=True, dir_okay=False, resolve_path=True),
)
@click.argument(
	"translated-file",
	type=click.Path(exists=True, dir_okay=False, resolve_path=True),
)
@pass_context
def update_translations(context: CliCtxObj, lang, untranslated_file, translated_file, app="_ALL_APPS"):
	"Update translated strings"
	import frappe.translate

	site = get_site(context)
	try:
		frappe.init(site)
		frappe.connect()
		frappe.translate.update_translations(lang, translated_file, APP_MAPPING.get(app, app))
	finally:
		frappe.destroy()


# @dokos: keep `cleanup-translations` a distinct command from the deprecated
# `import-translations` stub below. Upstream PR #40202 (click.Path port) clobbered this
# decorator into a second `@click.command("import-translations")`, which silently
# overwrote the stub in the name-keyed command registry (bench_helper.get_app_commands)
# and removed `cleanup-translations` from the CLI. The `apps`/`langs` options and the
# APP_MAPPING translation of fork app names (dokos->erpnext, dodock->frappe) are dodock-specific.
@click.command("cleanup-translations")
@click.option("--app", "apps", type=(str), multiple=True)
@click.option("--lang", "langs", type=(str), multiple=True)
@pass_context
def cleanup_translations(context: CliCtxObj, apps, langs):
	"Cleanup translation files"
	import frappe.translate

	site = get_site(context)
	try:
		frappe.init(site)
		frappe.connect()
		frappe.translate.cleanup_translation_files([a.translate(APP_MAPPING) for a in apps], langs)
	finally:
		frappe.destroy()


@click.command("import-translations")
@pass_context
def import_translations():
	"""
	Deprecated
	"""
	click.echo(
		"""
		import-translations is deprecated.
		You can use update-translations instead.
		"""
	)


@click.command("migrate-translations")
@click.argument("source-app")
@click.argument("target-app")
@pass_context
def migrate_translations(context: CliCtxObj, source_app, target_app):
	"Migrate target-app-specific translations from source-app to target-app"
	import frappe.translate

	site = get_site(context)
	try:
		frappe.init(site)
		frappe.connect()
		frappe.translate.migrate_translations(source_app, target_app)
	finally:
		frappe.destroy()


commands = [
	build_message_files,
	get_untranslated,
	import_translations,
	new_language,
	update_translations,
	cleanup_translations,
	migrate_translations,
]
