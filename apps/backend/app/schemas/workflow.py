import re
from datetime import datetime
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

from app.services.http_step import HttpStepConfig
from app.services.integrations.catalog import get_action, get_provider


class WorkflowCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=160)
    definition: "WorkflowDefinition | None" = None


class WebhookTriggerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The webhook URL path is the workflow key. There are intentionally no
    # other authentication modes: inbound requests must be HMAC-signed.


class WorkflowTrigger(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["webhook", "integration"] = "webhook"
    config: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_trigger_config(self) -> "WorkflowTrigger":
        if self.type == "integration":
            cfg = IntegrationTriggerConfig(**self.config)
            provider = get_provider(cfg.provider)
            get_action(provider, cfg.event, kind="trigger")
        else:
            WebhookTriggerConfig(**self.config)
        return self


class AIStepConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operation: Literal["summarize"] | None = None


class WorkflowStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(
        min_length=1,
        max_length=80,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$",
    )
    type: Literal["ai", "http", "integration"]
    operation: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_step_config(self) -> "WorkflowStep":
        if self.type == "http":
            # Validate the config against HttpStepConfig — raises ValidationError
            # on bad input, which Pydantic surfaces as a 422 response.
            HttpStepConfig(**self.config)
        elif self.type == "ai":
            operation = self.operation or self.config.get("operation", "summarize")
            if operation != "summarize":
                raise ValueError(f"Unsupported AI operation: {operation!r}")
            AIStepConfig(**self.config)
        elif self.type == "integration":
            cfg = IntegrationStepConfig(**self.config)
            provider = get_provider(cfg.provider)
            get_action(provider, cfg.action, kind="action")
        return self


class IntegrationStepConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    provider: str
    action: str
    connection_id: str = Field(alias=AliasChoices("connection_id", "connectionId"))
    params: dict[str, Any] = Field(default_factory=dict)


class IntegrationTriggerConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    provider: str
    event: str
    connection_id: str = Field(alias=AliasChoices("connection_id", "connectionId"))


class WorkflowDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trigger: WorkflowTrigger = Field(default_factory=WorkflowTrigger)
    steps: list[WorkflowStep] = Field(min_length=1, max_length=20)

    _REF_RE = re.compile(r"\{([A-Za-z0-9_-]+)\.([A-Za-z0-9_]+)\}")
    _OUTPUT_FIELDS = {
        "http": frozenset({"status", "body", "headers", "truncated"}),
        "ai": frozenset({"text"}),
        "integration": frozenset({"status", "text", "body"}),
    }

    @model_validator(mode="after")
    def validate_steps(self):
        if len({step.id for step in self.steps}) != len(self.steps):
            raise ValueError("Workflow step ids must be unique")
        self._validate_step_references()
        return self

    def _validate_step_references(self) -> None:
        positions = {step.id: index for index, step in enumerate(self.steps)}
        for position, step in enumerate(self.steps):
            if step.type not in ("http", "integration"):
                continue
            texts: list[str] = [step.config.get("url", "")]
            texts.extend(step.config.get("headers", {}).values())
            if step.config.get("body") is not None:
                texts.append(step.config["body"])
            for text in texts:
                if not isinstance(text, str):
                    continue
                for target_id, field in self._REF_RE.findall(text):
                    if target_id not in positions:
                        raise ValueError(
                            f"Step {step.id!r} references unknown step {target_id!r}"
                        )
                    if positions[target_id] >= position:
                        raise ValueError(
                            f"Step {step.id!r} references step {target_id!r}, "
                            "which runs later"
                        )
                    allowed = self._OUTPUT_FIELDS[self.steps[positions[target_id]].type]
                    if field not in allowed:
                        raise ValueError(
                            f"Step {target_id!r} has no output field {field!r}"
                        )


class WorkflowUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    isActive: bool | None = None
    definition: WorkflowDefinition | None = None


class WorkflowResponse(BaseModel):
    id: str
    name: str
    webhookKey: str
    webhookUrl: str
    isActive: bool
    createdAt: datetime
    definition: WorkflowDefinition


class WebhookPayload(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
