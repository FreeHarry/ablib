{{ fullname | escape | underline }}

.. automodule:: {{ fullname }}
{%- if fullname != "ablib.ui.pathdialog" %}{# only names of its submodules #}
   :members:
{%- endif %}
