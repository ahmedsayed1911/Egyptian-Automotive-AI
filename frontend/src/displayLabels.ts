/** Arabic presentation labels for backend canonical enums. */
export const serviceRouteLabels: Record<string, string> = {
  mechanic: "ميكانيكي",
  auto_electrician: "كهربائي سيارات",
  brake_specialist: "متخصص فرامل",
  transmission_specialist: "متخصص فتيس أوتوماتيك",
  ac_technician: "متخصص تكييف سيارات",
  tire_shop: "متخصص إطارات وميزان",
  diagnostic_center: "مركز فحص بالكمبيوتر",
  towing: "ونش",
  roadside_assistance: "مساعدة على الطريق",
  emergency_services: "خدمات الطوارئ",
};

export function serviceRouteLabel(route: string): string {
  return serviceRouteLabels[route] ?? "جهة فحص متخصصة";
}
