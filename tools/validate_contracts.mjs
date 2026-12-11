import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(scriptDir, "..");
const failures = [];

function readJson(relativePath) {
  const absolutePath = path.join(rootDir, relativePath);
  try {
    return JSON.parse(fs.readFileSync(absolutePath, "utf8"));
  } catch (error) {
    failures.push(`${relativePath}: cannot parse JSON-compatible content: ${error.message}`);
    return null;
  }
}

function readExternalJson(filePath) {
  try {
    return JSON.parse(fs.readFileSync(path.resolve(filePath), "utf8"));
  } catch (error) {
    failures.push(`${filePath}: cannot parse external JSON: ${error.message}`);
    return null;
  }
}

function deepEqual(left, right) {
  return JSON.stringify(left) === JSON.stringify(right);
}

function resolveRef(rootSchema, reference) {
  if (!reference.startsWith("#/")) {
    throw new Error(`only local references are supported: ${reference}`);
  }
  return reference
    .slice(2)
    .split("/")
    .map((part) => part.replaceAll("~1", "/").replaceAll("~0", "~"))
    .reduce((current, part) => current[part], rootSchema);
}

function isType(value, expected) {
  if (expected === "null") return value === null;
  if (expected === "array") return Array.isArray(value);
  if (expected === "object") return value !== null && typeof value === "object" && !Array.isArray(value);
  if (expected === "integer") return Number.isInteger(value);
  if (expected === "number") return typeof value === "number" && Number.isFinite(value);
  return typeof value === expected;
}

function schemaErrors(schema, value, rootSchema, location = "$") {
  const errors = [];
  if (!schema || typeof schema !== "object") return errors;

  if (schema.$ref) {
    try {
      errors.push(...schemaErrors(resolveRef(rootSchema, schema.$ref), value, rootSchema, location));
    } catch (error) {
      errors.push(`${location}: ${error.message}`);
    }
  }

  if (Object.hasOwn(schema, "const") && !deepEqual(value, schema.const)) {
    errors.push(`${location}: expected constant ${JSON.stringify(schema.const)}`);
  }
  if (schema.enum && !schema.enum.some((candidate) => deepEqual(candidate, value))) {
    errors.push(`${location}: value is not in enum`);
  }

  if (schema.oneOf) {
    const matches = schema.oneOf.filter(
      (candidate) => schemaErrors(candidate, value, rootSchema, location).length === 0,
    ).length;
    if (matches !== 1) errors.push(`${location}: expected exactly one oneOf branch, got ${matches}`);
  }

  if (schema.allOf) {
    for (const candidate of schema.allOf) {
      errors.push(...schemaErrors(candidate, value, rootSchema, location));
    }
  }

  if (schema.if) {
    const conditionMatches = schemaErrors(schema.if, value, rootSchema, location).length === 0;
    if (conditionMatches && schema.then) {
      errors.push(...schemaErrors(schema.then, value, rootSchema, location));
    }
    if (!conditionMatches && schema.else) {
      errors.push(...schemaErrors(schema.else, value, rootSchema, location));
    }
  }

  if (schema.type && !isType(value, schema.type)) {
    errors.push(`${location}: expected type ${schema.type}`);
    return errors;
  }

  if (typeof value === "string") {
    if (schema.minLength !== undefined && value.length < schema.minLength) {
      errors.push(`${location}: shorter than minLength ${schema.minLength}`);
    }
    if (schema.maxLength !== undefined && value.length > schema.maxLength) {
      errors.push(`${location}: longer than maxLength ${schema.maxLength}`);
    }
    if (schema.pattern && !new RegExp(schema.pattern).test(value)) {
      errors.push(`${location}: does not match pattern ${schema.pattern}`);
    }
    if (schema.format === "uuid" && !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value)) {
      errors.push(`${location}: invalid UUID`);
    }
    if (schema.format === "date-time" && Number.isNaN(Date.parse(value))) {
      errors.push(`${location}: invalid date-time`);
    }
  }

  if (typeof value === "number" && Number.isFinite(value)) {
    if (schema.minimum !== undefined && value < schema.minimum) {
      errors.push(`${location}: smaller than minimum ${schema.minimum}`);
    }
    if (schema.maximum !== undefined && value > schema.maximum) {
      errors.push(`${location}: larger than maximum ${schema.maximum}`);
    }
    if (schema.exclusiveMinimum !== undefined && value <= schema.exclusiveMinimum) {
      errors.push(`${location}: must be greater than ${schema.exclusiveMinimum}`);
    }
  }

  if (Array.isArray(value)) {
    if (schema.minItems !== undefined && value.length < schema.minItems) {
      errors.push(`${location}: fewer than ${schema.minItems} items`);
    }
    if (schema.maxItems !== undefined && value.length > schema.maxItems) {
      errors.push(`${location}: more than ${schema.maxItems} items`);
    }
    if (schema.uniqueItems && new Set(value.map((item) => JSON.stringify(item))).size !== value.length) {
      errors.push(`${location}: duplicate array items`);
    }
    if (schema.items) {
      value.forEach((item, index) => {
        errors.push(...schemaErrors(schema.items, item, rootSchema, `${location}[${index}]`));
      });
    }
  }

  if (value !== null && typeof value === "object" && !Array.isArray(value)) {
    for (const requiredKey of schema.required ?? []) {
      if (!Object.hasOwn(value, requiredKey)) errors.push(`${location}: missing required property ${requiredKey}`);
    }
    for (const [key, childValue] of Object.entries(value)) {
      if (schema.properties?.[key]) {
        errors.push(...schemaErrors(schema.properties[key], childValue, rootSchema, `${location}.${key}`));
      } else if (schema.additionalProperties === false) {
        errors.push(`${location}: unexpected property ${key}`);
      } else if (schema.additionalProperties && typeof schema.additionalProperties === "object") {
        errors.push(...schemaErrors(schema.additionalProperties, childValue, rootSchema, `${location}.${key}`));
      }
    }
  }

  return errors;
}

function validateAgainstSchema(label, schema, value) {
  if (!schema || value === null) return;
  const errors = schemaErrors(schema, value, schema);
  if (errors.length > 0) failures.push(...errors.map((error) => `${label}: ${error}`));
  else console.log(`PASS schema ${label}`);
}

function selfTestValidator(eventSchema, validEvent) {
  if (!eventSchema || !validEvent) return;
  const missingRequired = structuredClone(validEvent);
  delete missingRequired.event_id;
  const wrongLifecycleTimestamp = structuredClone(validEvent);
  wrongLifecycleTimestamp.timestamps.ended_at = "2026-10-28T04:10:26.110Z";
  assert(
    schemaErrors(eventSchema, missingRequired, eventSchema).length > 0,
    "validator self-test: missing required event_id was accepted",
  );
  assert(
    schemaErrors(eventSchema, wrongLifecycleTimestamp, eventSchema).length > 0,
    "validator self-test: start event with non-null ended_at was accepted",
  );
  console.log("PASS validator rejects invalid event fixtures");
}

function selfTestLiveFrameValidator(liveFrameSchema, validFrame) {
  if (!liveFrameSchema || !validFrame) return;
  const missingSequence = structuredClone(validFrame);
  delete missingSequence.frame_sequence;
  const absoluteImagePath = structuredClone(validFrame);
  absoluteImagePath.image_path = "C:\\unsafe\\frame.jpg";
  assert(
    schemaErrors(liveFrameSchema, missingSequence, liveFrameSchema).length > 0,
    "validator self-test: live frame without frame_sequence was accepted",
  );
  assert(
    schemaErrors(liveFrameSchema, absoluteImagePath, liveFrameSchema).length > 0,
    "validator self-test: live frame with absolute image_path was accepted",
  );
  console.log("PASS validator rejects invalid live-frame fixtures");
}

function assert(condition, message) {
  if (!condition) failures.push(message);
}

function expectedRiskLevel(score) {
  if (score <= 24) return "LOW";
  if (score <= 49) return "MEDIUM";
  if (score <= 74) return "HIGH";
  return "CRITICAL";
}

function validateEventSemantics(label, event) {
  if (!event) return;
  const classMap = [
    ["moto", "two_wheelers"],
    ["truck", "four_wheelers"],
    ["bus", "four_wheelers"],
    ["person", "people"],
    ["car", "four_wheelers"],
  ];
  const expectedClass = classMap[event.object.class_id];
  assert(expectedClass?.[0] === event.object.class_name, `${label}: class id/name mismatch`);
  assert(expectedClass?.[1] === event.object.group, `${label}: class/group mismatch`);
  assert(event.object.bbox.x2 >= event.object.bbox.x1, `${label}: bbox x2 must be >= x1`);
  assert(event.object.bbox.y2 >= event.object.bbox.y1, `${label}: bbox y2 must be >= y1`);
  assert(event.risk.level === expectedRiskLevel(event.risk.score), `${label}: risk level does not match score`);
  const expectedDedup = [event.camera_id, event.roi_id, event.event_type, event.canonical_track_id].join(":");
  assert(event.dedup_key === expectedDedup, `${label}: dedup_key does not match locked fields/order`);
  assert(Date.parse(event.timestamps.last_observed_at) >= Date.parse(event.timestamps.started_at), `${label}: last_observed_at precedes started_at`);
  if (event.timestamps.ended_at !== null) {
    assert(Date.parse(event.timestamps.ended_at) >= Date.parse(event.timestamps.last_observed_at), `${label}: ended_at precedes last_observed_at`);
  }
  for (const mediaPath of Object.values(event.media)) {
    if (mediaPath !== null) assert(!path.isAbsolute(mediaPath), `${label}: media path must be relative`);
  }
}

function validateLiveFrameSemantics(label, frame) {
  if (!frame) return;
  const classMap = [
    ["moto", "two_wheelers"],
    ["truck", "four_wheelers"],
    ["bus", "four_wheelers"],
    ["person", "people"],
    ["car", "four_wheelers"],
  ];
  assert(!path.isAbsolute(frame.image_path), `${label}: image_path must be relative`);
  for (const object of frame.objects) {
    const expectedClass = classMap[object.class_id];
    assert(expectedClass?.[0] === object.class_name, `${label}: class id/name mismatch`);
    assert(expectedClass?.[1] === object.group, `${label}: class/group mismatch`);
    assert(object.bbox.x2 >= object.bbox.x1, `${label}: bbox x2 must be >= x1`);
    assert(object.bbox.y2 >= object.bbox.y1, `${label}: bbox y2 must be >= y1`);
    assert(object.bbox.x2 <= frame.source.width, `${label}: bbox exceeds source width`);
    assert(object.bbox.y2 <= frame.source.height, `${label}: bbox exceeds source height`);
  }
}

function validateAiSemantics(config) {
  if (!config) return;
  const expectedClasses = [
    { id: 0, name: "moto", group: "two_wheelers" },
    { id: 1, name: "truck", group: "four_wheelers" },
    { id: 2, name: "bus", group: "four_wheelers" },
    { id: 3, name: "person", group: "people" },
    { id: 4, name: "car", group: "four_wheelers" },
  ];
  assert(deepEqual(config.classes, expectedClasses), "ai config: class mapping/order differs from approved contract");
  const enabledModels = config.model_chain.filter((model) => model.enabled);
  assert(enabledModels.length >= 1, "ai config: at least one model must be enabled");
  assert(
    enabledModels.every((model) => model.verified === true),
    "ai config: every enabled model must be verified before acting as primary or fallback",
  );
  for (const model of config.model_chain) {
    if (model.enabled || model.verified) {
      assert(Boolean(model.path), `ai config: ${model.name} needs a path when enabled or verified`);
    }
    if (model.enabled && model.path) {
      assert(fs.existsSync(path.join(rootDir, model.path)), `ai config: enabled model file not found: ${model.path}`);
    }
  }
  assert(config.tracker.track_low_threshold <= config.tracker.track_high_threshold, "ai config: low tracker threshold exceeds high threshold");
  assert(config.schema_version === "1.1.0", "ai config: expected schema 1.1.0");
  assert(config.association.person_moto.enabled === true, "ai config: person_moto association must be enabled");
  assert(config.association.person_moto.confirmation_frames === 5, "ai config: person_moto confirmation must default to 5 frames");
  assert(config.association.person_moto.release_frames === 10, "ai config: person_moto release must default to 10 frames");
  assert(config.video.reconnect_initial_delay_seconds <= config.video.reconnect_max_delay_seconds, "ai config: reconnect initial delay exceeds maximum");
}

function validateEventsSemantics(config) {
  if (!config) return;
  const expectedGroups = {
    people: ["person"],
    two_wheelers: ["moto"],
    four_wheelers: ["truck", "bus", "car"],
  };
  assert(deepEqual(config.object_groups, expectedGroups), "events config: object groups differ from approved mapping");
  assert(
    deepEqual(config.dedup.fields, ["camera_id", "roi_id", "event_type", "canonical_track_id"]),
    "events config: dedup fields/order differ from approved contract",
  );
  assert(config.rules.restricted.default_groups_forbidden.length === 0, "events config: restricted default must be empty and set per ROI");
  assert(config.rules.loitering.duration_seconds === 30, "events config: loitering duration must default to 30 seconds");
  assert(config.rules.loitering.movement_allowed === true, "events config: loitering movement must be allowed");
  assert(config.timing.end_grace_seconds === 2, "events config: end grace must default to 2 seconds");
  assert(config.timing.cooldown_seconds === (["2.0.0", "3.0.0"].includes(config.schema_version) ? 10 : 30), "events config: cooldown differs from the approved version default");
  if (["2.0.0", "3.0.0"].includes(config.schema_version)) {
    assert(config.risk.mode === "manual_per_type", "events config: v2 uses manual levels");
    assert(Object.values(config.risk.levels_by_event_type).every(level=>level === "HIGH"), "events config: each type defaults to HIGH");
    const scope = config.schema_version === "3.0.0" ? "camera_session_roi_event_type_track" : "camera_roi_event_type";
    assert(config.timing.cooldown_scope === scope, "events config: cooldown scope differs from its approved version");
  }

  const sortedLevels = [...config.risk.levels].sort((left, right) => left.minimum - right.minimum);
  assert(sortedLevels[0]?.minimum === 0, "events config: risk levels must start at 0");
  assert(sortedLevels.at(-1)?.maximum === 100, "events config: risk levels must end at 100");
  for (let index = 1; index < sortedLevels.length; index += 1) {
    assert(sortedLevels[index].minimum === sortedLevels[index - 1].maximum + 1, "events config: risk levels must be contiguous and non-overlapping");
  }
  assert(!path.isAbsolute(config.media.relative_root), "events config: media root must be relative");
}

function validateEnvExample() {
  const envPath = path.join(rootDir, ".env.example");
  const content = fs.readFileSync(envPath, "utf8");
  const variables = new Map(
    content
      .split(/\r?\n/)
      .filter((line) => line && !line.startsWith("#"))
      .map((line) => {
        const separator = line.indexOf("=");
        return [line.slice(0, separator), line.slice(separator + 1)];
      }),
  );
  const secretNames = [
    "DATABASE_PASSWORD",
    "REDIS_PASSWORD",
    "JWT_SECRET",
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHAT_ID",
    "GMAIL_SMTP_USER",
    "GMAIL_SMTP_APP_PASSWORD",
    "GMAIL_SMTP_RECIPIENT",
    "CAMERA_RTSP_URL",
  ];
  for (const name of secretNames) {
    assert(variables.has(name), `.env.example: missing ${name}`);
    assert(variables.get(name) === "", `.env.example: ${name} must be empty`);
  }
  console.log("PASS secret placeholders .env.example");
}

const eventSchema = readJson("docs/contracts/event-schema-v1.json");
const liveFrameSchema = readJson("docs/contracts/live-frame-schema-v1.json");
const aiSchemaV1 = readJson("docs/contracts/ai-config-schema-v1.json");
const aiSchemaV11 = readJson("docs/contracts/ai-config-schema-v1.1.json");
const eventsSchema = readJson("docs/contracts/events-config-schema-v1.json");
const alertsSchema = readJson("docs/contracts/alerts-config-schema-v1.json");
const startEvent = readJson("docs/contracts/examples/event-start-v1.json");
const endEvent = readJson("docs/contracts/examples/event-end-v1.json");
const liveFrame = readJson("docs/contracts/examples/live-frame-v1.json");
const aiConfig = readJson("config/ai.yaml");
const eventsConfig = readJson("config/events.yaml");
const alertsConfig = readJson("config/alerts.yaml");
const eventsSchemaV2 = readJson("docs/contracts/events-config-schema-v2.json");
const eventsConfigV2 = readJson("docs/contracts/examples/events-config-v2.json");
const eventsSchemaV3 = readJson("docs/contracts/events-config-schema-v3.json");
const eventsConfigV3 = readJson("docs/contracts/examples/events-config-v3.json");
const detectionSchema = readJson("docs/contracts/detection-config-schema-v1.json");
const detectionConfig = readJson("config/detection.yaml");
const storageSchema = readJson("docs/contracts/storage-config-schema-v1.json");
const storageConfig = readJson("config/storage.yaml");
const attributesSchema = readJson("docs/contracts/event-attributes-schema-v1.1.json");
const attributesExample = readJson("docs/contracts/examples/event-attributes-v1.1.json");

validateAgainstSchema("event-start-v1.json", eventSchema, startEvent);
validateAgainstSchema("event-end-v1.json", eventSchema, endEvent);
validateAgainstSchema("live-frame-v1.json", liveFrameSchema, liveFrame);
const aiSchema = aiConfig?.schema_version === "1.1.0" ? aiSchemaV11 : aiSchemaV1;
validateAgainstSchema("config/ai.yaml", aiSchema, aiConfig);
validateAgainstSchema("config/events.yaml", eventsConfig?.schema_version === "3.0.0" ? eventsSchemaV3 : eventsConfig?.schema_version === "2.0.0" ? eventsSchemaV2 : eventsSchema, eventsConfig);
validateAgainstSchema("config/detection.yaml", detectionSchema, detectionConfig);
if (detectionConfig?.status) {
  assert(
    detectionConfig.status.publish_interval_seconds < detectionConfig.status.ttl_seconds,
    "detection config: publish_interval_seconds must be smaller than ttl_seconds",
  );
}
validateAgainstSchema("config/storage.yaml", storageSchema, storageConfig);
if (storageConfig) {
  assert(
    storageConfig.clip_retention_days <= storageConfig.snapshot_retention_days,
    "storage config: clip_retention_days should not exceed snapshot_retention_days",
  );
  assert(
    storageConfig.snapshot_retention_days <= storageConfig.history_retention_days,
    "storage config: snapshot_retention_days should not exceed history_retention_days",
  );
}
validateAgainstSchema("config/alerts.yaml", alertsSchema, alertsConfig);
validateAgainstSchema("examples/events-config-v2.json", eventsSchemaV2, eventsConfigV2);
validateAgainstSchema("examples/events-config-v3.json", eventsSchemaV3, eventsConfigV3);
const invalidRegionalV3 = structuredClone(eventsConfigV3);
invalidRegionalV3.timing.cooldown_scope = "camera_roi_event_type";
assert(schemaErrors(eventsSchemaV3, invalidRegionalV3, eventsSchemaV3).length > 0, "events config v3 must reject regional cooldown");
assert(deepEqual(eventsConfigV3.dedup.fields, eventsConfigV2.dedup.fields), "events config v3 must preserve wire dedup fields");
validateAgainstSchema("examples/event-attributes-v1.1.json", attributesSchema, attributesExample);
for (const level of eventsConfigV2?.risk?.levels ?? []) {
  const score = eventsConfigV2.risk.compatibility_scores[level.name];
  assert(score >= level.minimum && score <= level.maximum, `events config v2: score must match ${level.name}`);
}
const capture = attributesExample?.evidence;
if (capture) {
  const box = capture.bbox_at_capture;
  assert(box.x1 < box.x2 && box.x2 <= capture.source_width && box.y1 < box.y2 && box.y2 <= capture.source_height,
    "event attributes: capture bbox must fit the source image");
}
assert(alertsConfig?.lease_seconds > alertsConfig?.timeout_seconds, "alerts: lease must outlast the send timeout");
assert(alertsConfig?.retry_delays_seconds?.length === alertsConfig?.max_attempts - 1, "alerts: one delay between attempts");
selfTestValidator(eventSchema, startEvent);
selfTestLiveFrameValidator(liveFrameSchema, liveFrame);
validateEventSemantics("event-start-v1.json", startEvent);
validateEventSemantics("event-end-v1.json", endEvent);
validateLiveFrameSemantics("live-frame-v1.json", liveFrame);
validateAiSemantics(aiConfig);
validateEventsSemantics(eventsConfig);
validateEnvExample();

const externalEventPath = process.env.FA26AI42_EVENT_FIXTURE;
if (externalEventPath) {
  const externalEvent = readExternalJson(externalEventPath);
  const externalLabel = path.basename(externalEventPath);
  validateAgainstSchema(externalLabel, eventSchema, externalEvent);
  validateEventSemantics(externalLabel, externalEvent);
}

const externalLiveFramePath = process.env.FA26AI42_LIVE_FRAME_FIXTURE;
if (externalLiveFramePath) {
  const externalLiveFrame = readExternalJson(externalLiveFramePath);
  const externalLabel = path.basename(externalLiveFramePath);
  validateAgainstSchema(externalLabel, liveFrameSchema, externalLiveFrame);
  validateLiveFrameSemantics(externalLabel, externalLiveFrame);
}

if (failures.length > 0) {
  console.error(`\nFAILED ${failures.length} contract check(s):`);
  for (const failure of failures) console.error(`- ${failure}`);
  process.exitCode = 1;
} else {
  console.log("\nPASS all Task 01 contract checks");
}
