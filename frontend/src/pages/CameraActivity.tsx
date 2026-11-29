import { useState } from "react";
import { IndividualAlertList } from "../alerts/IndividualAlertList";
import { useIndividualHandling } from "../alerts/IndividualAlertActions";
import type { AlertChip } from "../alerts/types";
import { useAlerts } from "../alerts/useAlerts";
import { liveMessages } from "../i18n/liveMessages";
import type { Locale } from "../i18n/messages";
import { recordName } from "./displayIdentity";

export function CameraActivity({cameraId,cameraName,locale="vi"}: {cameraId:string;cameraName?:string;locale?:Locale}) {
  const [chip,setChip]=useState<AlertChip>("pending");
  const feed=useAlerts({camera_id:cameraId,chip});
  const handling=useIndividualHandling(feed.refresh,locale);
  return <aside className="camera-activity grouped-camera-activity" aria-label={liveMessages[locale].activity}>
    <IndividualAlertList feed={feed} chip={chip} onChip={setChip} scopeKey={cameraId} scopeLabel={recordName(cameraName,cameraId,"Camera")} onHandle={handling.handle} locale={locale}/>
    {handling.confirmation}
  </aside>;
}
