"""Central authorization gateway.

Every action — voice, typed chat, API calls, automation, agents and generated
code — passes through this one place. It combines the persistent permission
policy with a risk tier and the owner-identity session so typed input cannot
silently bypass owner authorization for sensitive work.
"""

from __future__ import annotations

from dataclasses import dataclass

LOW = 'low'
MEDIUM = 'medium'
HIGH = 'high'

RISK_TIERS: dict[str, str] = {
    # LOW — read-only or trivially reversible
    'fs.read': LOW,
    'screen.capture': LOW,
    'clipboard.read': LOW,
    'mail.read': LOW,
    'calendar.read': LOW,
    'browser.control': LOW,
    'apps.control': LOW,
    'image.generate': LOW,
    # MEDIUM — creates or modifies things
    'fs.write': MEDIUM,
    'clipboard.write': MEDIUM,
    'input.control': MEDIUM,
    'system.settings': MEDIUM,
    'memory.write': MEDIUM,
    'memory.delete': MEDIUM,
    'calendar.write': MEDIUM,
    'audio.record': MEDIUM,
    # HIGH — destructive, external or privileged
    'fs.delete': HIGH,
    'system.power': HIGH,
    'shell.execute': HIGH,
    'plugins.install': HIGH,
    'communication.send': HIGH,
    'mail.send': HIGH,
}

UNKNOWN_TIER = MEDIUM


@dataclass(frozen=True)
class Decision:
    permission: str
    risk: str
    policy: str
    allowed: bool
    needs_owner: bool
    needs_approval: bool
    reason: str


class AuthorizationGateway:
    def __init__(self, policy, owner=None, audit=None) -> None:
        self.policy = policy
        self.owner = owner
        self.audit = audit

    def risk(self, permission: str) -> str:
        return RISK_TIERS.get(permission, UNKNOWN_TIER)

    def owner_active(self) -> bool:
        if self.owner is None:
            return False
        try:
            return self.owner.session_valid()
        except Exception:
            return False

    def check(self, permission: str) -> Decision:
        level = self.policy.level(permission)
        risk = self.risk(permission)
        if level == 'deny':
            return Decision(permission, risk, level, False, False, False, 'blocked by security policy')

        needs_owner = risk == HIGH
        if needs_owner and not self.owner_active():
            return Decision(
                permission, risk, level, False, True, True,
                'owner authentication required for high-risk action',
            )
        needs_approval = level == 'ask' or risk == HIGH
        return Decision(permission, risk, level, True, needs_owner, needs_approval, 'ok')

    def authorize(self, permission: str, *, tool: str = '', confirmed: bool = False) -> tuple[bool, str]:
        """Return (allowed, reason). 'ask' outcomes report needs_confirmation."""
        decision = self.check(permission)
        if not decision.allowed:
            self._log('gateway.block', tool=tool, permission=permission, reason=decision.reason, risk=decision.risk)
            return False, decision.reason
        if decision.needs_approval and not confirmed:
            self._log('gateway.confirm', tool=tool, permission=permission, risk=decision.risk)
            return False, 'needs_confirmation'
        self._log('gateway.allow', tool=tool, permission=permission, risk=decision.risk)
        return True, 'ok'

    def _log(self, event: str, **fields) -> None:
        if self.audit is None:
            return
        try:
            self.audit.log(event, **fields)
        except Exception:
            pass
