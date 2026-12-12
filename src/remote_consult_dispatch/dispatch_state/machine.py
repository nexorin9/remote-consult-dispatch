"""受理状态机。

正向生命周期：submitted -> analyzing -> pending_confirm -> dispatched -> returned/confirmed。
内部态：pending_writeback / offline_queue / analysis_failed。
所有非法跃迁都拒绝并留审计；模型/降级链路不得直接推进到 dispatched。
"""

from __future__ import annotations

from ..errors import STATE_INVALID_TRANSITION, AppError

STATES: tuple[str, ...] = (
    "submitted",
    "analyzing",
    "pending_confirm",
    "pending_writeback",
    "offline_queue",
    "analysis_failed",
    "dispatched",
    "returned",
    "confirmed",
)

# 完整跃迁表：源状态 -> 允许的目标状态集合。
TRANSITIONS: dict[str, frozenset[str]] = {
    "submitted": frozenset({"analyzing", "offline_queue"}),
    "analyzing": frozenset({"pending_confirm", "analysis_failed", "offline_queue"}),
    "analysis_failed": frozenset({"analyzing", "offline_queue", "pending_confirm"}),
    "pending_confirm": frozenset({"dispatched", "pending_writeback", "offline_queue"}),
    "pending_writeback": frozenset({"dispatched", "returned", "pending_confirm", "offline_queue"}),
    "offline_queue": frozenset({"submitted", "analyzing", "pending_writeback"}),
    "dispatched": frozenset({"returned", "confirmed"}),
    "returned": frozenset({"pending_confirm"}),
    "confirmed": frozenset(),
}

TERMINAL_STATES: frozenset[str] = frozenset({"confirmed"})


def can_transition(current: str, target: str, degraded: bool = False) -> bool:
    """目标是否在跃迁表内；降级态禁止任何进入 dispatched 的跃迁。"""
    if degraded and target == "dispatched":
        return False
    return target in TRANSITIONS.get(current, frozenset())


class StateMachine:
    """把状态迁移、持久化和审计写在一个原子操作里。

    dao 为 None 时用进程内字典保底，便于纯状态机测试。
    """

    def __init__(self, dao=None, audit=None):
        self.dao = dao
        self.audit = audit
        self._states: dict[str, str] = {}
        self._local_audit: list[dict] = []

    def current_state(self, request_id: str) -> str:
        if self.dao is not None:
            record = self.dao.get_request(request_id)
            if record is None:
                raise AppError(
                    STATE_INVALID_TRANSITION,
                    "申请单不存在，无法读取状态",
                    {"request_id": request_id},
                )
            return record["state"]
        return self._states.get(request_id, "submitted")

    def _write_audit(
        self,
        request_id: str,
        actor: str,
        action: str,
        metadata: dict,
    ) -> None:
        if self.audit is not None:
            self.audit.append(
                request_id, actor, action, metadata=metadata
            )
            return
        if self.dao is not None:
            self.dao.append_audit(
                request_id,
                actor,
                action,
                metadata=metadata,
            )
            return
        self._local_audit.append(
            {
                "request_id": request_id,
                "actor": actor,
                "action": action,
                "metadata": metadata,
            }
        )

    def transition(
        self,
        request_id: str,
        target: str,
        actor: str = "system",
        degraded: bool = False,
    ) -> str:
        """执行跃迁；非法目标写审计后抛 STATE_INVALID_TRANSITION。"""
        current = self.current_state(request_id)
        info = {"from": current, "to": target, "degraded": bool(degraded)}
        if target not in TRANSITIONS or not can_transition(current, target, degraded):
            self._write_audit(
                request_id,
                actor,
                "state_transition_rejected",
                {**info, "error": STATE_INVALID_TRANSITION},
            )
            raise AppError(
                STATE_INVALID_TRANSITION,
                f"非法状态跃迁: {current} -> {target}",
                info,
            )
        if self.dao is not None:
            with self.dao.transaction():
                self.dao.set_request_state(request_id, target, degraded=degraded)
                self._write_audit(request_id, actor, "state_transition", info)
        else:
            self._states[request_id] = target
            self._write_audit(request_id, actor, "state_transition", info)
        return target

    def audit_events(self) -> list[dict]:
        """无 dao / 无 audit 时的进程内审计，供独立状态机测试断言。"""
        return list(self._local_audit)


__all__ = [
    "STATES",
    "TERMINAL_STATES",
    "TRANSITIONS",
    "StateMachine",
    "can_transition",
]
