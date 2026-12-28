import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import "bootstrap/dist/css/bootstrap.min.css";
import "./index.css";
import { AuthProvider } from "./auth";
import Layout from "./Layout";
import Login from "./pages/Login";
import Stores from "./pages/Stores";
import StoreForm from "./pages/StoreForm";

ReactDOM.createRoot(document.getElementById("root")).render(
  <BrowserRouter>
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<Layout />}>
          <Route path="/stores" element={<Stores />} />
          <Route path="/stores/new" element={<StoreForm />} />
          <Route path="/stores/:id" element={<StoreForm />} />
        </Route>
        <Route path="*" element={<Navigate to="/stores" replace />} />
      </Routes>
    </AuthProvider>
  </BrowserRouter>
);