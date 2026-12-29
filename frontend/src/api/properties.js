// frontend/src/api/properties.js

import API from "./client";

/* CREATE a property */
export const createProperty = async (payload) => {
  const { data } = await API.post("/properties/", payload);
  return data;
};

/* LIST all properties for current org
   Bundle 3: each property includes offers_water_deposit,
   offers_garbage_deposit, offers_electricity_deposit and
   offers_service_charge_deposit. */
export const getProperties = async () => {
  const { data } = await API.get("/properties/");
  return data;
};

/* GET single property details */
export const getProperty = async (propertyId) => {
  const { data } = await API.get(`/properties/${propertyId}`);
  return data;
};

/* UPDATE a property (landlord only)
   payload: any of { name, address, city, country,
                     offers_water_deposit, offers_garbage_deposit,
                     offers_electricity_deposit, offers_service_charge_deposit } */
export const updateProperty = async (propertyId, payload) => {
  const { data } = await API.put(`/properties/${propertyId}`, payload);
  return data;
};

/* DELETE a property (landlord only, Item 7). The server refuses a property
   that still has units. */
export const deleteProperty = async (propertyId) => {
  const { data } = await API.delete(`/properties/${propertyId}`);
  return data;
};

/* ASSIGN manager to a property */
export const assignManager = async (propertyId, userId) => {
  const { data } = await API.post(`/properties/${propertyId}/assign-manager`, {
    user_id: userId,
  });
  return data;
};

/* REMOVE manager from a property */
export const removeManager = async (propertyId, userId) => {
  const { data } = await API.delete(
    `/properties/${propertyId}/remove-manager/${userId}`
  );
  return data;
};

/* ASSIGN finance manager to a property */
export const assignFinance = async (propertyId, userId) => {
  const { data } = await API.post(`/properties/${propertyId}/assign-finance`, {
    user_id: userId,
  });
  return data;
};

/* REMOVE finance manager from a property */
export const removeFinance = async (propertyId, userId) => {
  const { data } = await API.delete(
    `/properties/${propertyId}/remove-finance/${userId}`
  );
  return data;
};
