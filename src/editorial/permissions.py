"""Explicit, independent source permissions; absent or malformed grants deny."""
import hashlib

RIGHTS = ('personal_reading', 'automated_collection', 'full_text_extraction',
          'storage', 'rule_analysis', 'local_model', 'external_ai')


def allowed(source, *rights):
    metadata = getattr(source, 'metadata', None)
    policy = metadata.get('permissions') if isinstance(metadata, dict) else None
    return isinstance(policy, dict) and all(name in RIGHTS and policy.get(name) is True for name in rights)


def source_id(source):
    return hashlib.sha256(f'{source.type}:{source.src}'.encode('utf-8')).hexdigest()


def external_source_ids(config):
    return {source_id(source) for source in config.body
            if source.type == 'rss' and allowed(source, 'personal_reading',
                'automated_collection', 'storage', 'rule_analysis', 'external_ai')}
