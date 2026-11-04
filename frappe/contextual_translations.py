from frappe import _

# @dokos: "Check" as a fieldtype is a checkbox, not a cheque. The Select control translates its
# options in the context of the field's parent DocType, so every DocType listing fieldtypes needs
# its own entry — otherwise the lookup falls back to the context-free "Check", which ERPNext's
# French catalog translates as "Chèque".
_("Check", context="DocField")
_("Check", context="Custom Field")
_("Check", context="Customize Form Field")
_("Check", context="Report Column")
_("Check", context="Report Filter")
_("Check", context="Web Form Field")
_("Check", context="Web Template Field")

# @dokos: Web Page "Text Align" options; the context-free "Left" and "Right" read "Parti" and
# "Droit" in French, which is wrong for an alignment.
_("Left", context="Web Page")
_("Right", context="Web Page")

# @dokos: the "Run" field of Automation Event Subscription names an Automation Run (a noun,
# « Exécution »); the context-free "Run" is a button label (« Exécuter »).
_("Run", context="Automation Event Subscription")
