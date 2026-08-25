use pyo3::exceptions::PyRuntimeError;
use pyo3::prelude::*;

#[pyclass(name = "Engine")]
struct PyEngine {
    inner: ::kitchenpulse_engine::Engine,
}

#[pymethods]
impl PyEngine {
    #[new]
    fn new(data_dir: String, db_path: String) -> PyResult<Self> {
        let inner = ::kitchenpulse_engine::Engine::open(&data_dir, &db_path).map_err(err)?;
        Ok(Self { inner })
    }

    fn process_transcript(&self, transcript: &str, source: &str) -> PyResult<String> {
        self.inner.process_transcript_json(transcript, source).map_err(err)
    }

    fn apply_intent(&self, intent_json: &str, transcript: &str, source: &str) -> PyResult<String> {
        let alert = self
            .inner
            .apply_intent_json(intent_json, transcript, source)
            .map_err(err)?;
        serde_json::to_string(&alert).map_err(|e| PyRuntimeError::new_err(e.to_string()))
    }

    fn list_alerts(&self) -> PyResult<String> {
        self.inner.list_alerts_json().map_err(err)
    }

    #[pyo3(signature = (id, resolution=None))]
    fn resolve_alert(&self, id: &str, resolution: Option<&str>) -> PyResult<Option<String>> {
        match self.inner.resolve_alert(id, resolution) {
            Ok(Some(alert)) => Ok(Some(
                serde_json::to_string(&alert).map_err(|e| PyRuntimeError::new_err(e.to_string()))?,
            )),
            Ok(None) => Ok(None),
            Err(e) => Err(err(e)),
        }
    }

    fn floor_state(&self) -> PyResult<String> {
        self.inner.floor_state_json().map_err(err)
    }
}

fn err(e: ::kitchenpulse_engine::Error) -> PyErr {
    PyRuntimeError::new_err(e.to_string())
}

#[pymodule]
fn kitchenpulse_engine(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<PyEngine>()?;
    Ok(())
}
