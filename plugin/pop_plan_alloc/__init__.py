def classFactory(iface):
    from .pop_plan_plugin import PopPlanPlugin
    return PopPlanPlugin(iface)
