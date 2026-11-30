"""Source-use grants: unknown and malformed values are never authorization."""
import hashlib

RIGHTS = ('personal_reading', 'automated_collection', 'full_text_extraction',
          'storage', 'rule_analysis', 'local_model', 'external_ai', 'personal_use')


def allowed(source, *rights):
    metadata = getattr(source, 'metadata', None)
    policy = metadata.get('permissions') if isinstance(metadata, dict) else None
    if not isinstance(policy, dict):
        return False
    def granted(name):
        if name not in RIGHTS:
            return False
        # A denied or malformed combined grant cannot be bypassed by older fields.
        if name in ('personal_reading', 'storage', 'rule_analysis') and 'personal_use' in policy and policy['personal_use'] is not True:
            return False
        # Explicit legacy restrictions always override the combined permission.
        if name in policy:
            return policy[name] is True
        if name in ('personal_reading', 'storage', 'rule_analysis'):
            return policy.get('personal_use') is True
        return False
    return all(granted(name) for name in rights)


def source_id(source):
    return hashlib.sha256(f'{source.type}:{source.src}'.encode('utf-8')).hexdigest()


def external_source_ids(config):
    return {source_id(source) for source in config.body
            if source.type == 'rss' and allowed(source, 'personal_reading',
                'automated_collection', 'storage', 'rule_analysis', 'external_ai')}
