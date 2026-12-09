"""Completion contracts attached to validating codecs, independent of modules."""
from functools import wraps


def described(codec, *, hint=None, **metadata):
    @wraps(codec)
    def convert(node):
        return codec(node)
    if hint:
        convert.value_hint = hint
    for field, value in metadata.items():
        setattr(convert, field, value)
    return convert


def reference(codec, *kinds, builtins=(), hint=None, fixed_scope=None):
    return described(codec, hint=hint, reference_kinds=kinds, choices=tuple(builtins), fixed_scope=fixed_scope)


def sequence(codec, entry):
    return described(codec, completion_shape="sequence", entry_codec=entry)


def entries(codec, entry, arguments, *, field=None, actions=None):
    return described(codec, completion_shape="entries", entry_codec=entry,
                     arguments=arguments, collection_field=field, action_arguments=actions or {})


def opaque(codec, hint):
    return described(codec, hint=hint, completion_shape="opaque")
